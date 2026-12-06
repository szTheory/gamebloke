"""Container safety envelope for the Phase 44 owner run (Docker, argument lists only).

This module holds everything that touches Docker for the Golden Sun stop attribution: the
one invariant create argument builder (decoy controls and real attempts share it), the
decoy-only weakened variant used to prove each negative control can fail, the inspect gate,
the bounded Docker client, the output splitter, the attempt wrapper and the name-guarded
cleanup. Nothing here reads or prints a ROM byte, a mount source or a host path; checkers
return stable codes only. Every path is testable offline through an in-process transport.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase44_trace as _trace  # noqa: E402  (the same module object main() runs from)
from phase35_benchmark import BenchError, run_bounded  # noqa: E402
from phase44_trace import (  # noqa: E402,F401
    CONTROL_EXPECT, CONTROL_IDS, CONTROL_REASON, NO_BUILD_REASONS, NR, PRIVATE_ROOT,
    STDOUT_LIMIT, TRACE_LIMIT, TraceError, control_rom_bytes, observe_attempt, refuse,
    write_control_roms,
)

NAME_PREFIX = "gamebloke-golden-sun-"
IMAGE_REPO = "gamebloke-golden-sun-runner"
PROJECT_LABEL = "gamebloke.project=gamebloke"
TASK_LABEL = "gamebloke.task=golden-sun-trace"
ROM_DST = "/rom/in.gba"
SCRATCH_DST = "/scratch"
SCRATCH_TMPFS = "/scratch:rw,noexec,nosuid,nodev,size=64m,mode=1777"
USER_CANDIDATES = ("65534:65534", "0:0")
BASE_IMAGE = ("ubuntu:26.04@sha256:"
              "6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c")
RUNNER_PATH_IN_CONTAINER = "/usr/local/bin/gamebloke-run"
ATTEMPT_FRAMES = 120
TRACE_MARKER = "GBL44-TRACE"
RC_MARKER = "GBL44-RC"
TRACE_FILE = "/scratch/t.jsonl"
OWNER_FILE_NAME = "Golden Sun (USA, Europe).gba"
RELAX_CHOICES = ("rootfs", "mount", "network", "ipc", "caps")
DOCKER_TIMEOUT = 600.0
DOCKER_OUTPUT_LIMIT = STDOUT_LIMIT + TRACE_LIMIT
ALLOWED_DOCKER = (
    ("version",), ("image", "inspect"), ("pull",), ("build",), ("create",), ("inspect",),
    ("start",), ("rm",), ("rmi",), ("ps",), ("images",), ("kill",))
MEMORY_BYTES = 1024 * 1024 * 1024
NANO_CPUS = 2000000000

NAME_RE = re.compile(r"^" + re.escape(NAME_PREFIX) + r"[a-z0-9-]+-[0-9]+-[0-9]+$")
ROLE_RE = re.compile(r"^[a-z0-9-]{1,24}$")
IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:@/-]*$")
TASK_IMAGE_RE = re.compile(r"^" + re.escape(IMAGE_REPO) + r"(:[A-Za-z0-9_.-]+)?$")
RC_LINE = re.compile(r"^" + RC_MARKER + r" ([0-9]{1,3})$")
DECOY_DIR = re.compile(r"^decoy-[A-Za-z0-9]+$")
ROM_PATH_RE = re.compile(r"^/[A-Za-z0-9._/-]+$")
RECEIPT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def container_name(role: str, pid: int, epoch: int) -> str:
    if not isinstance(role, str) or ROLE_RE.match(role) is None:
        raise refuse("container-name-invalid", "role must be 1-24 of a-z, 0-9 and hyphen")
    for value in (pid, epoch):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise refuse("container-name-invalid", "pid and epoch must be non-negative integers")
    return "%s%s-%d-%d" % (NAME_PREFIX, role, pid, epoch)


def mount_arg(src: str) -> str:
    """The single read-only file mount value with the source as one CSV-quoted field."""
    if not isinstance(src, str) or not src.startswith("/"):
        raise refuse("mount-src-invalid", "the mount source must be an absolute path")
    if '"' in src or "\n" in src or "\r" in src or "\x00" in src:
        raise refuse("mount-src-invalid", "the mount source has a quote, newline or NUL")
    return 'type=bind,"src=%s",dst=%s,readonly' % (src, ROM_DST)


def create_argv(name: str, image_ref: str, src: str, user: str,
                command: Sequence[str]) -> List[str]:
    """The one invariant docker create argument list (decoy controls and real attempts)."""
    if not isinstance(name, str) or NAME_RE.match(name) is None:
        raise refuse("container-name-invalid", "the container name does not match the task shape")
    if not isinstance(image_ref, str) or IMAGE_RE.match(image_ref) is None:
        raise refuse("image-ref-invalid", "the image reference has an unexpected shape")
    if user not in USER_CANDIDATES:
        raise refuse("user-invalid", "the user must be one of the accepted candidates")
    if not isinstance(command, (list, tuple)) or not command or \
            any(not isinstance(part, str) for part in command):
        raise refuse("command-invalid", "the command must be a non-empty string list")
    return [
        "docker", "create", "--name", name, "--pull", "never",
        "--label", PROJECT_LABEL, "--label", TASK_LABEL,
        "--read-only", "--network", "none", "--ipc", "none", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--pids-limit", "64", "--cpus", "2",
        "--memory", "1g", "--log-driver", "none", "--user", user,
        "--tmpfs", SCRATCH_TMPFS, "--mount", mount_arg(src), image_ref,
    ] + list(command)


def _check_decoy(decoy_src: str, private_root: str) -> None:
    def real() -> TraceError:
        return refuse("sensitivity-real-path", "the source is not a decoy file under the root")
    if not isinstance(decoy_src, str) or not isinstance(private_root, str):
        raise real()
    if not decoy_src.startswith("/") or not private_root.startswith("/"):
        raise real()
    parts = decoy_src.split("/")
    if "" in parts[1:] or "." in parts or ".." in parts:
        raise real()
    for index in range(len(parts) - 1):
        if parts[index] == "private" and parts[index + 1] == "owner-roms":
            raise real()
    parent = os.path.dirname(decoy_src)
    if DECOY_DIR.match(os.path.basename(parent)) is None:
        raise real()
    if os.path.dirname(parent) != private_root.rstrip("/"):
        raise real()
    try:
        info = os.lstat(decoy_src)
    except OSError:
        raise real()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise real()


def sensitivity_argv(name: str, image_ref: str, decoy_src: str, user: str,
                     command: Sequence[str], private_root: str,
                     relax: Sequence[str]) -> List[str]:
    """The invariant list with exactly the named protections weakened; decoy sources only."""
    if isinstance(relax, str) or not relax or any(item not in RELAX_CHOICES for item in relax):
        raise refuse("sensitivity-relax-invalid", "relax must name known protections")
    _check_decoy(decoy_src, private_root)
    argv = create_argv(name, image_ref, decoy_src, user, command)
    chosen = set(relax)
    if "rootfs" in chosen:
        argv.remove("--read-only")
    if "mount" in chosen:
        index = argv.index("--mount") + 1
        argv[index] = argv[index][:-len(",readonly")]
    if "network" in chosen:
        index = argv.index("--network") + 1
        argv[index] = "bridge"
    if "ipc" in chosen:
        index = argv.index("--ipc")
        del argv[index:index + 2]
    if "caps" in chosen:
        index = argv.index("--cap-drop")
        del argv[index:index + 2]
    return argv


def _is_list(value: Any) -> bool:
    return isinstance(value, list)


def _tmpfs_ok(host: Dict[str, Any]) -> bool:
    tmpfs = host.get("Tmpfs")
    if not isinstance(tmpfs, dict) or sorted(tmpfs) != [SCRATCH_DST]:
        return False
    options = set(str(tmpfs[SCRATCH_DST]).split(","))
    return {"rw", "noexec", "nosuid", "nodev", "size=64m", "mode=1777"} <= options


def _mounts_code(doc: Dict[str, Any], expected_source: str) -> Optional[str]:
    host = doc.get("HostConfig") or {}
    binds = host.get("Binds")
    if binds:
        return "inspect-mounts"
    specs = host.get("Mounts")
    if _is_list(specs):
        spec_binds = [m for m in specs if isinstance(m, dict) and m.get("Type") == "bind"]
        if len(spec_binds) != 1 or spec_binds[0].get("Target") != ROM_DST or \
                spec_binds[0].get("ReadOnly") is not True:
            return "inspect-mounts"
    mounts = doc.get("Mounts")
    if not _is_list(mounts):
        return "inspect-mounts"
    bind_count = 0
    for mount in mounts:
        if not isinstance(mount, dict):
            return "inspect-mounts"
        kind = mount.get("Type")
        if kind == "bind":
            bind_count += 1
            if mount.get("Destination") != ROM_DST or mount.get("RW") is not False or \
                    mount.get("Source") != expected_source:
                return "inspect-mounts"
        elif kind == "tmpfs":
            if mount.get("Destination") != SCRATCH_DST:
                return "inspect-tmpfs"
        else:
            return "inspect-mounts"
    if bind_count != 1:
        return "inspect-mounts"
    return None


def check_inspect(inspect_bytes: bytes, expected_name: str, expected_image_id: str,
                  expected_user: str, expected_source: str) -> Optional[str]:
    """None when every invariant holds, else one stable code. Never returns a path."""
    try:
        data = json.loads(inspect_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "inspect-malformed"
    if not _is_list(data) or len(data) != 1 or not isinstance(data[0], dict):
        return "inspect-count"
    doc = data[0]
    config = doc.get("Config") if isinstance(doc.get("Config"), dict) else {}
    host = doc.get("HostConfig") if isinstance(doc.get("HostConfig"), dict) else {}
    name = doc.get("Name")
    if not isinstance(name, str) or name != "/" + expected_name or \
            not name.startswith("/" + NAME_PREFIX):
        return "inspect-name"
    if doc.get("Image") != expected_image_id:
        return "inspect-image"
    if host.get("ReadonlyRootfs") is not True:
        return "inspect-rootfs"
    if host.get("NetworkMode") != "none":
        return "inspect-network"
    if host.get("IpcMode") != "none":
        return "inspect-ipc"
    if host.get("Privileged") is not False:
        return "inspect-privileged"
    if host.get("CapDrop") != ["ALL"] or host.get("CapAdd"):
        return "inspect-caps"
    secopt = host.get("SecurityOpt")
    if not _is_list(secopt) or not any(
            item in ("no-new-privileges", "no-new-privileges:true") for item in secopt) or \
            any(item not in ("no-new-privileges", "no-new-privileges:true")
                for item in secopt):
        return "inspect-secopt"
    if host.get("PidsLimit") != 64 or host.get("Memory") != MEMORY_BYTES or \
            host.get("NanoCpus") != NANO_CPUS:
        return "inspect-limits"
    log = host.get("LogConfig")
    if not isinstance(log, dict) or log.get("Type") != "none":
        return "inspect-logging"
    if config.get("User") != expected_user:
        return "inspect-user"
    labels = config.get("Labels")
    if not isinstance(labels, dict):
        return "inspect-labels"
    for label in (PROJECT_LABEL, TASK_LABEL):
        key, _sep, value = label.partition("=")
        if labels.get(key) != value:
            return "inspect-labels"
    if not _tmpfs_ok(host):
        return "inspect-tmpfs"
    return _mounts_code(doc, expected_source)


def _malformed(detail: str) -> TraceError:
    return refuse("output-malformed", detail)


def split_attempt_output(stdout_bytes: bytes) -> Tuple[bytes, bytes, int]:
    """Split wrapper output into (result JSON, trace text, runner status) by marker lines."""
    if not isinstance(stdout_bytes, bytes):
        raise _malformed("output is not bytes")
    lines = stdout_bytes.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    marker = TRACE_MARKER.encode("ascii")
    positions = [i for i, line in enumerate(lines) if line == marker]
    if len(positions) != 1:
        raise _malformed("the trace marker line is missing or repeated")
    if not lines:
        raise _malformed("output is empty")
    rc_match = RC_LINE.match(lines[-1].decode("ascii", "replace"))
    if rc_match is None or positions[0] == len(lines) - 1:
        raise _malformed("the final status marker line is missing")
    status = int(rc_match.group(1))
    if status > 255:
        raise _malformed("the runner status is out of range")
    json_part = b"\n".join(lines[:positions[0]]).rstrip(b"\n")
    trace_lines = [line for line in lines[positions[0] + 1:-1] if line]
    trace_part = b"".join(line + b"\n" for line in trace_lines)
    if b"GBL44-" in json_part or b"GBL44-" in trace_part:
        raise _malformed("marker text inside a data part")
    if len(json_part) > STDOUT_LIMIT or len(trace_part) > TRACE_LIMIT:
        raise _malformed("a part exceeds its size cap")
    return json_part, trace_part, status


WRAPPER_SCRIPT = (
    '"$@"; rc=$?; printf \'\\n%s\\n\' ' + TRACE_MARKER + '; '
    'if [ -f ' + TRACE_FILE + ' ]; then cat ' + TRACE_FILE + '; fi; '
    'printf \'\\n%s %s\\n\' ' + RC_MARKER + ' "$rc"; exit 0')


def attempt_wrapper(mask: int, capacity: int, frames: int, rom_path: str) -> List[str]:
    """Shell invocation that runs the runner, prints markers and always exits 0."""
    for value, low, high, label in ((mask, 0, 255, "mask"), (frames, 1, 100000, "frames"),
                                    (capacity, 0, 65536, "capacity")):
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise refuse("wrapper-invalid", "%s is out of range" % label)
    if mask != 0 and capacity < 1:
        raise refuse("wrapper-invalid", "a traced attempt needs a capacity")
    if not isinstance(rom_path, str) or ROM_PATH_RE.match(rom_path) is None or \
            rom_path.startswith(SCRATCH_DST):
        raise refuse("wrapper-invalid", "the ROM path has an unexpected shape")
    argv = ["sh", "-c", WRAPPER_SCRIPT, "gbl44", RUNNER_PATH_IN_CONTAINER, "--rom", rom_path,
            "--frames", str(frames)]
    if mask != 0:
        argv += ["--trace-mask", str(mask), "--trace-capacity", str(capacity),
                 "--trace-output", TRACE_FILE]
    return argv


def _docker_refusal(code: str, detail: str) -> TraceError:
    return refuse(code, detail)


class DockerClient:
    """Argument-list Docker driver with an allow-list, hard timeouts and capped output."""

    def __init__(self, docker: str = "docker", transport: Any = None,
                 output_limit: int = DOCKER_OUTPUT_LIMIT) -> None:
        self.docker = docker
        self.transport = transport
        self.output_limit = output_limit
        self.last_stderr = b""

    @staticmethod
    def check_allowed(args: Sequence[str]) -> List[str]:
        items = list(args)
        if items and items[0] == "docker":
            items = items[1:]
        if not items or any(not isinstance(part, str) for part in items):
            raise _docker_refusal("docker-subcommand-refused", "empty or non-string arguments")
        for allowed in ALLOWED_DOCKER:
            if tuple(items[:len(allowed)]) == allowed:
                return items
        raise _docker_refusal("docker-subcommand-refused", "subcommand is not allow-listed")

    def run(self, args: Sequence[str], timeout: float = DOCKER_TIMEOUT,
            stdin_bytes: Optional[bytes] = None) -> Tuple[int, bytes]:
        items = self.check_allowed(args)
        self.last_stderr = b""
        if self.transport is not None:
            status, out = self.transport.call(items, timeout, stdin_bytes)
            if len(out) > self.output_limit:
                raise _docker_refusal("docker-output-too-large", "output exceeds the cap")
            return int(status), out
        argv = [self.docker] + items
        if stdin_bytes is None:
            try:
                status, out, err, _elapsed = run_bounded(
                    argv, timeout=timeout, output_limit=self.output_limit, check=False)
                self.last_stderr = err
            except BenchError as exc:
                if exc.code == "process-timeout":
                    raise _docker_refusal("docker-timeout", "a docker call timed out")
                if exc.code == "process-output-too-large":
                    raise _docker_refusal("docker-output-too-large", "output exceeds the cap")
                raise _docker_refusal("docker-unavailable", "the docker executable did not run")
            return status, out
        return self._run_with_stdin(argv, timeout, stdin_bytes)

    def _run_with_stdin(self, argv: List[str], timeout: float,
                        stdin_bytes: bytes) -> Tuple[int, bytes]:
        try:
            child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            raise _docker_refusal("docker-unavailable", "the docker executable did not run")
        try:
            out, _err = child.communicate(stdin_bytes, timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, 9)
            except OSError:
                pass
            child.communicate()
            raise _docker_refusal("docker-timeout", "a docker call timed out")
        if len(out) > self.output_limit:
            raise _docker_refusal("docker-output-too-large", "output exceeds the cap")
        return int(child.returncode), out

    def available(self) -> bool:
        try:
            status, _out = self.run(["version", "--format", "{{.Server.Version}}"], 30.0)
        except (TraceError, BenchError):
            return False
        return status == 0

    def require_available(self) -> None:
        if not self.available():
            raise _docker_refusal("docker-unavailable", "the docker daemon did not answer")


def docker_available(client: DockerClient) -> bool:
    return client.available()


def _lines(out: bytes) -> List[str]:
    return [line for line in out.decode("utf-8", "replace").splitlines() if line]


def _inspect_name(client: DockerClient, ref: str) -> Optional[str]:
    status, out = client.run(["inspect", ref], 60.0)
    if status != 0:
        return None
    try:
        data = json.loads(out.decode("utf-8"))
        name = data[0]["Name"]
    except (ValueError, KeyError, IndexError, TypeError, UnicodeDecodeError):
        return None
    return name if isinstance(name, str) else None


def _image_guard(client: DockerClient, ref: str) -> bool:
    status, out = client.run(["image", "inspect", ref], 60.0)
    if status != 0:
        return False
    try:
        doc = json.loads(out.decode("utf-8"))[0]
        tags = doc.get("RepoTags") or []
        labels = (doc.get("Config") or {}).get("Labels") or {}
    except (ValueError, IndexError, TypeError, AttributeError, UnicodeDecodeError):
        return False
    key, _sep, value = TASK_LABEL.partition("=")
    return ref in tags and labels.get(key) == value


def _task_label_guard(client: DockerClient, ref: str) -> bool:
    """True only when the container inspect document carries the task label."""
    status, out = client.run(["inspect", ref], 60.0)
    if status != 0:
        return False
    try:
        labels = (json.loads(out.decode("utf-8"))[0].get("Config") or {}).get("Labels") or {}
    except (ValueError, IndexError, TypeError, AttributeError, UnicodeDecodeError):
        return False
    key, _sep, value = TASK_LABEL.partition("=")
    return isinstance(labels, dict) and labels.get(key) == value


def cleanup_resources(client: DockerClient, container_names: Sequence[str],
                      image_ref: Any) -> Dict[str, Any]:
    """Remove only task-named containers and the task image; never prune; report leftovers."""
    if image_ref is None:
        refs: List[str] = []
    elif isinstance(image_ref, str):
        refs = [image_ref]
    else:
        refs = list(image_ref)
    for ref in refs:
        if ref == BASE_IMAGE or ref.startswith("ubuntu"):
            raise refuse("cleanup-base-image-protected", "the base image is never removed")
        if TASK_IMAGE_RE.match(ref) is None:
            raise refuse("cleanup-foreign-image", "the image is not the task image repository")
    present: List[str] = []
    for ref in container_names:
        name = _inspect_name(client, ref)
        if name is None:
            continue
        if not name.startswith("/" + NAME_PREFIX) or NAME_RE.match(name[1:]) is None \
                or not _task_label_guard(client, ref):
            raise refuse("cleanup-foreign-name", "a container does not carry the task prefix")
        present.append(name[1:])
    for ref in refs:
        status, _out = client.run(["image", "inspect", ref], 60.0)
        if status == 0 and not _image_guard(client, ref):
            raise refuse("cleanup-foreign-image", "the image lacks the task label")
    failed: List[str] = []
    removed = 0
    for name in present:
        status, _out = client.run(["rm", "-f", name], 120.0)
        if status == 0:
            removed += 1
        else:
            failed.append("container-rm-failed")
    image_removed = False
    for ref in refs:
        status, _out = client.run(["image", "inspect", ref], 60.0)
        if status != 0:
            continue
        status, _out = client.run(["rmi", ref], 120.0)
        if status == 0:
            image_removed = True
        else:
            failed.append("image-rmi-failed")
    leftovers = list_leftovers(client)
    return {"containers_removed": removed, "image_removed": image_removed,
            "failed": failed, "leftovers": leftovers,
            "clean": not failed and not leftovers}


def list_leftovers(client: DockerClient) -> List[str]:
    """Container names and image tags that still carry the task prefix."""
    status, out = client.run(
        ["ps", "-a", "--filter", "name=" + NAME_PREFIX, "--format", "{{.Names}}"], 60.0)
    names = [n for n in _lines(out) if n.startswith(NAME_PREFIX)] if status == 0 else []
    status, out = client.run(["images", "--format", "{{.Repository}}:{{.Tag}}"], 60.0)
    images = [n for n in _lines(out) if n.split(":")[0] == IMAGE_REPO] if status == 0 else []
    return sorted(names) + sorted(images)


def _discover(client: DockerClient) -> Tuple[List[str], List[str]]:
    leftovers = list_leftovers(client)
    containers = [n for n in leftovers if not n.startswith(IMAGE_REPO + ":")]
    images = [n for n in leftovers if n.startswith(IMAGE_REPO + ":")]
    return containers, images


def command_cleanup(args: argparse.Namespace) -> int:
    root = Path(args.private_root)
    if RECEIPT_NAME.match(args.receipt_name) is None:
        raise refuse("cleanup-receipt-invalid", "the receipt name must be a plain file name")
    if not root.parent.is_dir():
        raise refuse("private-evidence-missing", "the private evidence root is not available")
    client = DockerClient(args.docker)
    client.require_available()
    containers, images = _discover(client)
    if args.image:
        images = [args.image]
    receipt = cleanup_resources(client, containers, images)
    root.mkdir(mode=0o700, exist_ok=True)
    try:
        fd = os.open(str(root / args.receipt_name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError as exc:
        raise refuse("cleanup-receipt-failed", "receipt: %s" % exc.strerror)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    os.chmod(str(root / args.receipt_name), 0o600)
    if not receipt["clean"]:
        raise refuse("cleanup-incomplete", "resources remain; see the receipt")
    print("cleanup ok")
    return 0


BUILD_SCHEMA = "gamebloke.phase44-build/1"
CONTROLS_SCHEMA = "gamebloke.phase44-controls/1"
DOCKERFILE_REL = "scripts/golden-sun/Dockerfile"
# run_bounded caps one process at 1320 seconds, so the build timeout sits just below it.
BUILD_TIMEOUT = 1300.0
REPO_ROOT = Path(__file__).resolve().parents[2]
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
IMAGE_ID_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DIGEST_IN_REF = re.compile(r"@(sha256:[0-9a-f]{64})$")
TOOLCHAIN_RE = re.compile(
    r"^cmake=[A-Za-z0-9.+~-]+;gcc=[A-Za-z0-9.+~-]+;arch=[A-Za-z0-9_.+~-]+$")
CONTROL_LINE = re.compile(r"^control ([a-z-]+) (denied|ok)$")
IDENTITY_LINE = re.compile(r"^identity (binary_sha256|toolchain) ([^ ]+)$")
CONTROLS_COMMAND = ["sh", "/usr/local/lib/gbl44/controls.sh"]
CONTAINER_ROM_DIR = "/usr/local/share/gbl44/"
IN_CONTAINER_IDS = CONTROL_IDS[1:10]
DENIAL_IDS = CONTROL_IDS[1:8]
PARITY_ROWS = (("parity-arm-swi", "arm-swi", "parity-arm"),
               ("parity-thumb-swi", "thumb-swi", "parity-thumb"))
PARITY_MASK = 14
PARITY_CAPACITY = 64
PARITY_FRAMES = 2
HOST_RUN_TIMEOUT = 120.0
BASE_DIGEST = BASE_IMAGE.split("@", 1)[1]


def _write_private(path: Path, data: bytes, exists_code: str = "receipt-exists") -> None:
    """Exclusive create with mode 0600; an existing file is a refusal, never overwritten."""
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise refuse(exists_code, "a receipt or log of that name already exists")
    except OSError as exc:
        raise refuse("receipt-write-failed", "%s: %s" % (path.name, exc.strerror))
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
    os.chmod(str(path), 0o600)


def _receipt_bytes(doc: Dict[str, Any]) -> bytes:
    return (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode("utf-8")


@contextlib.contextmanager
def make_decoy(private_root: Any, mode: int) -> Iterator[str]:
    """A decoy file shaped like the owner file under a fresh decoy- directory; removed after."""
    if isinstance(mode, bool) or not isinstance(mode, int) or not 0 <= mode <= 0o777 \
            or mode & 0o022:
        raise refuse("decoy-mode-invalid", "the decoy mode must not allow group or other write")
    root = str(private_root)
    if not os.path.isdir(root):
        raise refuse("private-root-missing", "the private root directory does not exist")
    folder = os.path.join(root, "decoy-" + secrets.token_hex(6))
    path = os.path.join(folder, OWNER_FILE_NAME)
    os.mkdir(folder, 0o700)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(control_rom_bytes("arm-swi"))
        os.chmod(path, mode)
        yield path
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
        try:
            os.rmdir(folder)
        except OSError:
            pass


# ---- build -------------------------------------------------------------------------------


def _git(repo: Any, args: Sequence[str], timeout: float = 120.0) -> Tuple[int, str]:
    try:
        status, out, _err, _elapsed = run_bounded(
            ["git", "-C", str(repo)] + list(args), timeout=timeout, output_limit=1 << 20,
            check=False)
    except BenchError as exc:
        raise refuse("build-git-failed", "git did not run: %s" % exc.code)
    return status, out.decode("utf-8", "replace")


def verify_context(ctx: Any, commit: str) -> Optional[str]:
    """None when the build context is a full-history clone at commit without private."""
    path = Path(str(ctx))
    if os.path.lexists(str(path / "private")):
        return "the context holds a private entry"
    if not (path / ".git").is_dir():
        return "the context has no .git directory"
    status, head = _git(path, ["rev-parse", "HEAD"])
    if status != 0 or head.strip() != commit:
        return "the context HEAD differs from the build commit"
    status, shallow = _git(path, ["rev-parse", "--is-shallow-repository"])
    if status != 0 or shallow.strip() != "false":
        return "the context history is shallow"
    if not (path / DOCKERFILE_REL).is_file():
        return "the context lacks the Dockerfile"
    return None


def _base_digest(client: DockerClient) -> Optional[str]:
    status, out = client.run(["image", "inspect", BASE_IMAGE], 60.0)
    if status != 0:
        return None
    try:
        entries = json.loads(out.decode("utf-8"))[0].get("RepoDigests") or []
    except (ValueError, IndexError, AttributeError, TypeError, UnicodeDecodeError):
        return None
    for entry in entries:
        match = DIGEST_IN_REF.search(entry) if isinstance(entry, str) else None
        if match is not None and match.group(1) == BASE_DIGEST:
            return match.group(1)
    # The reference is by digest, so a successful inspect names that exact image.
    return BASE_DIGEST


def _image_id(client: DockerClient, ref: str) -> Optional[str]:
    status, out = client.run(["image", "inspect", ref], 60.0)
    if status != 0:
        return None
    try:
        value = json.loads(out.decode("utf-8"))[0].get("Id")
    except (ValueError, IndexError, AttributeError, TypeError, UnicodeDecodeError):
        return None
    return value if isinstance(value, str) and IMAGE_ID_RE.match(value) else None


def _build_in_context(client: DockerClient, repo: Any, commit: str,
                      ref: str) -> Tuple[bool, bytes]:
    """Clone into a fresh temporary directory, verify it and run docker build; always clean."""
    ctx = tempfile.mkdtemp(prefix="gamebloke-golden-sun-ctx-")
    try:
        try:
            status, _out, _err, _elapsed = run_bounded(
                ["git", "clone", "--quiet", "--no-hardlinks", str(repo), ctx],
                timeout=300.0, output_limit=1 << 20, check=False)
        except BenchError as exc:
            return False, ("note: git clone did not run: %s\n" % exc.code).encode("utf-8")
        if status != 0:
            return False, b"note: git clone failed\n"
        note = verify_context(ctx, commit)
        if note is not None:
            return False, ("note: %s\n" % note).encode("utf-8")
        args = ["build", "-f", os.path.join(ctx, DOCKERFILE_REL),
                "--label", PROJECT_LABEL, "--label", TASK_LABEL,
                "--label", "gamebloke.commit=" + commit, "-t", ref, ctx]
        try:
            status, out = client.run(args, BUILD_TIMEOUT)
        except TraceError as exc:
            return False, ("note: docker build: %s\n" % exc.code).encode("utf-8")
        return status == 0, out + client.last_stderr
    finally:
        shutil.rmtree(ctx, ignore_errors=True)


def run_build(client: DockerClient, repo: Any, private_root: Any,
              receipt_name: str = "build.json") -> Dict[str, Any]:
    """Refuse a dirty tree, build the task image from a clone snapshot, record a receipt."""
    if not isinstance(receipt_name, str) or RECEIPT_NAME.match(receipt_name) is None:
        raise refuse("build-receipt-invalid", "the receipt name must be a plain file name")
    root = Path(str(private_root))
    status, porcelain = _git(repo, ["status", "--porcelain"])
    if status != 0:
        raise refuse("build-git-failed", "git status failed")
    if porcelain.strip():
        raise refuse("tree-dirty", "the working tree has uncommitted or untracked files")
    status, head = _git(repo, ["rev-parse", "HEAD"])
    commit = head.strip()
    if status != 0 or COMMIT_RE.match(commit) is None:
        raise refuse("build-git-failed", "HEAD is not a full commit hash")
    receipt_path = root / receipt_name
    log_path = root / (os.path.splitext(receipt_name)[0] + ".log")
    if os.path.lexists(str(receipt_path)) or os.path.lexists(str(log_path)):
        raise refuse("receipt-exists", "a receipt or log of that name already exists")
    receipt: Dict[str, Any] = {
        "schema": BUILD_SCHEMA, "outcome": "blocked", "blocked_reason": NR,
        "build_commit": commit, "base_image_digest": NR, "task_image_ref": NR,
        "task_image_id": NR}
    log: Optional[bytes] = None
    if not client.available():
        receipt["blocked_reason"] = "docker-unavailable"
    else:
        digest = _base_digest(client)
        if digest is None:
            client.run(["pull", BASE_IMAGE], 900.0)
            digest = _base_digest(client)
        if digest is None:
            receipt["blocked_reason"] = "base-image-unavailable"
        else:
            receipt["base_image_digest"] = digest
            ref = "%s:%s" % (IMAGE_REPO, commit[:12])
            built, log = _build_in_context(client, repo, commit, ref)
            log = log or b"no build output\n"
            image_id = _image_id(client, ref) if built else None
            if image_id is None:
                receipt["blocked_reason"] = "image-build-failed"
            else:
                receipt.update(outcome="ok", blocked_reason="none", task_image_ref=ref,
                               task_image_id=image_id)
    root.mkdir(mode=0o700, exist_ok=True)
    if log is not None:
        _write_private(log_path, log)
    _write_private(receipt_path, _receipt_bytes(receipt))
    return receipt


def command_build(args: argparse.Namespace) -> int:
    root = Path(args.private_root)
    if not root.parent.is_dir():
        raise refuse("private-evidence-missing", "the private evidence root is not available")
    receipt = run_build(DockerClient(args.docker), REPO_ROOT, root, args.receipt_name)
    if receipt["outcome"] == "ok":
        print("build-outcome: ok")
    else:
        print("build-outcome: blocked reason=%s" % receipt["blocked_reason"])
    return 0


# ---- controls ----------------------------------------------------------------------------


def parse_control_output(out: bytes) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Strictly parse the controls script lines into (observed per id, identity)."""
    def bad(detail: str) -> TraceError:
        return refuse("controls-output-malformed", detail)
    try:
        lines = out.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise bad("the output is not ASCII")
    if len(lines) != len(IN_CONTAINER_IDS) + 2:
        raise bad("unexpected line count")
    observed: Dict[str, str] = {}
    for control_id, line in zip(IN_CONTAINER_IDS, lines):
        match = CONTROL_LINE.match(line)
        if match is None or match.group(1) != control_id:
            raise bad("a control line is missing or out of order")
        observed[control_id] = match.group(2)
    identity: Dict[str, str] = {}
    for key, line in zip(("binary_sha256", "toolchain"), lines[len(IN_CONTAINER_IDS):]):
        match = IDENTITY_LINE.match(line)
        if match is None or match.group(1) != key:
            raise bad("an identity line is missing or out of order")
        identity[key] = match.group(2)
    if SHA256_RE.match(identity["binary_sha256"]) is None:
        raise bad("the binary digest is not 64 lowercase hex")
    if TOOLCHAIN_RE.match(identity["toolchain"]) is None:
        raise bad("the toolchain text does not match the grammar")
    return observed, identity


def parity_difference(container_obs: Dict[str, Any], host_obs: Dict[str, Any]) -> Optional[str]:
    """Name of the first parity field that differs, or None when they agree."""
    left, right = container_obs["attempt"], host_obs["attempt"]
    for key in ("status", "reason", "cycles", "instructions", "rom_sha256"):
        if left[key] != right[key]:
            return key
    if container_obs["exception"] != host_obs["exception"]:
        return "exception"
    count_left = container_obs["trace"]["records"] if container_obs["trace"] else None
    count_right = host_obs["trace"]["records"] if host_obs["trace"] else None
    if count_left != count_right:
        return "trace-count"
    return None


def _host_run(host_runner: Any, argv: List[str]) -> Tuple[int, bytes]:
    if callable(host_runner):
        status, out = host_runner(argv)
        return int(status), out
    try:
        status, out, _err, _elapsed = run_bounded(
            argv, timeout=HOST_RUN_TIMEOUT, output_limit=STDOUT_LIMIT, check=False)
    except BenchError as exc:
        raise refuse("host-runner-failed", "the host runner did not run: %s" % exc.code)
    return status, out


def _row(control_id: str, observed: str, result: str) -> Dict[str, str]:
    return {"id": control_id, "expect": CONTROL_EXPECT[control_id], "observed": observed,
            "result": result}


def _fail_row(control_id: str) -> Dict[str, str]:
    other = "ok" if CONTROL_EXPECT[control_id] == "denied" else "denied"
    return _row(control_id, other, "fail")


def _not_run_row(control_id: str) -> Dict[str, str]:
    return _row(control_id, NR, "not-run")


def _prefix_rows(inspect_code: Optional[str], observed: Optional[Dict[str, str]],
                 sensitivity: Dict[str, str]) -> List[Dict[str, str]]:
    """The first ten rows with fail-fast; a denial passes only with a live sensitivity probe."""
    rows: List[Dict[str, str]] = []
    failed = False
    for control_id in CONTROL_IDS[:10]:
        if failed:
            rows.append(_not_run_row(control_id))
        elif control_id == "inspect-config":
            if inspect_code is None:
                rows.append(_row(control_id, "ok", "pass"))
            else:
                rows.append(_fail_row(control_id))
                failed = True
        else:
            value = observed[control_id] if observed is not None else None
            live = control_id not in DENIAL_IDS or sensitivity.get(control_id) == "ok"
            if value == CONTROL_EXPECT[control_id] and live:
                rows.append(_row(control_id, value, "pass"))
            else:
                rows.append(_fail_row(control_id))
                failed = True
    return rows


def _first_failure(rows: Sequence[Dict[str, str]]) -> Optional[str]:
    for row in rows:
        if row["result"] == "fail":
            return row["id"]
    return None


class _Session:
    """Names, creates, inspects and removes the containers of one controls run."""

    def __init__(self, client: DockerClient, build_receipt: Dict[str, Any]) -> None:
        self.client = client
        self.image_ref = build_receipt["task_image_ref"]
        self.image_id = build_receipt["task_image_id"]
        self.pid = os.getpid()
        self.epoch = int(time.time())
        self.counter = 0
        self.live: List[str] = []

    def name(self, role: str) -> str:
        self.counter += 1
        return container_name(role, self.pid, self.epoch + self.counter)

    def create(self, argv: List[str]) -> str:
        name = argv[argv.index("--name") + 1]
        status, _out = self.client.run(argv)
        if status != 0:
            raise refuse("container-create-failed", "docker create did not succeed")
        self.live.append(name)
        return name

    def inspect_code(self, name: str, user: str, source: str) -> Optional[str]:
        status, out = self.client.run(["inspect", name], 60.0)
        if status != 0:
            raise refuse("container-inspect-failed", "docker inspect did not succeed")
        return check_inspect(out, name, self.image_id, user, source)

    def start(self, name: str) -> bytes:
        status, out = self.client.run(["start", "-a", name], 300.0)
        if status != 0:
            raise refuse("container-start-failed", "docker start did not succeed")
        return out

    def remove(self, name: str) -> bool:
        """Guarded removal; True when docker reported the container removed."""
        if NAME_RE.match(name) is None:
            raise refuse("container-name-invalid", "refusing to remove a foreign name")
        if name in self.live:
            self.live.remove(name)
        status, _out = self.client.run(["rm", "-f", name], 120.0)
        return status == 0

    def remove_all(self) -> None:
        for name in list(self.live):
            try:
                self.remove(name)
            except TraceError:
                pass


def _run_sensitivity(session: _Session, private_root: str, mode: int,
                     suffix: str) -> Dict[str, str]:
    """Run the script in a deliberately weakened decoy container; report each probe."""
    with make_decoy(private_root, mode) as decoy:
        name = session.name("sensitivity" + suffix)
        argv = sensitivity_argv(name, session.image_ref, decoy, "0:0", CONTROLS_COMMAND,
                                private_root, RELAX_CHOICES)
        session.create(argv)
        observed, _identity = parse_control_output(session.start(name))
        session.remove(name)
    return {control_id: observed[control_id] for control_id in DENIAL_IDS}


def _parity_row(session: _Session, kind: str, role: str, source: str, user: str,
                host_runner: Any, host_rom: str, scratch: str) -> Optional[str]:
    """None when the container and host runs agree, else a short detail string."""
    name = session.name(role)
    command = attempt_wrapper(PARITY_MASK, PARITY_CAPACITY, PARITY_FRAMES,
                              CONTAINER_ROM_DIR + kind + ".gba")
    session.create(create_argv(name, session.image_ref, source, user, command))
    code = session.inspect_code(name, user, source)
    if code is not None:
        session.remove(name)
        return code
    out = session.start(name)
    session.remove(name)
    try:
        js, trace_text, _rc = split_attempt_output(out)
        container_obs = observe_attempt(js, trace_text)
        trace_path = os.path.join(scratch, kind + ".jsonl")
        host_argv = [host_runner if isinstance(host_runner, str) else "gamebloke-run",
                     "--rom", host_rom, "--frames", str(PARITY_FRAMES),
                     "--trace-mask", str(PARITY_MASK), "--trace-capacity", str(PARITY_CAPACITY),
                     "--trace-output", trace_path]
        _status, host_out = _host_run(host_runner, host_argv)
        host_trace = Path(trace_path).read_bytes() if os.path.exists(trace_path) else None
        host_obs = observe_attempt(host_out, host_trace)
    except TraceError as exc:
        return exc.code
    return parity_difference(container_obs, host_obs)


def _controls_pass(session: _Session, user: str, private_root: str, host_runner: Any,
                   mode: int, scratch: str, host_roms: Dict[str, str]) -> Dict[str, Any]:
    suffix = "" if user == USER_CANDIDATES[0] else "-root"
    result: Dict[str, Any] = {"user": user, "inspect_code": "none", "sensitivity": {},
                              "identity": {}, "parity": {}}
    with make_decoy(private_root, mode) as decoy:
        name = session.name("controls" + suffix)
        session.create(create_argv(name, session.image_ref, decoy, user, CONTROLS_COMMAND))
        code = session.inspect_code(name, user, decoy)
        if code is not None:
            result["inspect_code"] = code
            session.remove(name)
            result["rows"] = _prefix_rows(code, None, {})
        else:
            observed, identity = parse_control_output(session.start(name))
            session.remove(name)
            result["identity"] = identity
            result["sensitivity"] = _run_sensitivity(session, private_root, mode, suffix)
            result["real_observed"] = observed
            result["rows"] = _prefix_rows(None, observed, result["sensitivity"])
        rows = result["rows"]
        if _first_failure(rows) is None:
            for control_id, kind, role in PARITY_ROWS:
                detail = _parity_row(session, kind, role + suffix, decoy, user, host_runner,
                                     host_roms[kind], scratch)
                result["parity"][control_id] = "ok" if detail is None else detail
                if detail is None:
                    rows.append(_row(control_id, "ok", "pass"))
                else:
                    rows.append(_fail_row(control_id))
                    break
        for control_id in CONTROL_IDS[len(rows):]:
            rows.append(_not_run_row(control_id))
    return result


def _controls_receipt(build_receipt: Dict[str, Any], rows: List[Dict[str, str]],
                      user: str, identity: Dict[str, str], sensitivity: Dict[str, str],
                      inspect_code: str, parity: Dict[str, str],
                      real_observed: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    failing = _first_failure(rows)
    reason = "none" if failing is None else CONTROL_REASON[failing]
    return {
        "schema": CONTROLS_SCHEMA, "outcome": "pass" if failing is None else "blocked",
        "blocked_reason": reason, "container_user": user,
        "identity": {
            "build_commit": build_receipt["build_commit"],
            "base_image_digest": build_receipt["base_image_digest"],
            "task_image_id": build_receipt["task_image_id"],
            "binary_sha256": identity.get("binary_sha256", NR),
            "toolchain": identity.get("toolchain", NR)},
        "rows": rows, "sensitivity": sensitivity, "inspect_code": inspect_code,
        "parity": parity, "real_observed": real_observed or {}}


def _check_build_receipt(build_receipt: Any) -> None:
    if not isinstance(build_receipt, dict) or build_receipt.get("schema") != BUILD_SCHEMA \
            or build_receipt.get("outcome") != "ok":
        raise refuse("build-receipt-invalid", "the build receipt is missing or not ok")
    if not isinstance(build_receipt.get("build_commit"), str) or \
            COMMIT_RE.match(build_receipt["build_commit"]) is None or \
            not isinstance(build_receipt.get("task_image_id"), str) or \
            IMAGE_ID_RE.match(build_receipt["task_image_id"]) is None or \
            not isinstance(build_receipt.get("base_image_digest"), str) or \
            not isinstance(build_receipt.get("task_image_ref"), str) or \
            TASK_IMAGE_RE.match(build_receipt["task_image_ref"]) is None:
        raise refuse("build-receipt-invalid", "the build receipt fields are malformed")


def run_controls(client: DockerClient, build_receipt: Dict[str, Any], private_root: Any,
                 host_runner: Any, decoy_mode: int = 0o600) -> Dict[str, Any]:
    """Run every control against decoys only and return the controls receipt.

    There is no ROM parameter: the only mount source this function can build is a decoy
    created under the private root. host_runner is an executable path or a callable
    taking the argument list and returning (status, stdout bytes).
    """
    _check_build_receipt(build_receipt)
    root = os.path.realpath(str(private_root))
    if not os.path.isdir(root):
        raise refuse("private-root-missing", "the private root directory does not exist")
    if not client.available():
        rows = [_not_run_row(control_id) for control_id in CONTROL_IDS]
        receipt = _controls_receipt(build_receipt, rows, NR, {}, {}, "none", {})
        receipt["outcome"] = "blocked"
        receipt["blocked_reason"] = "docker-unavailable"
        return receipt
    session = _Session(client, build_receipt)
    scratch = tempfile.mkdtemp(prefix="gamebloke-golden-sun-parity-")
    try:
        write_control_roms(Path(scratch))
        host_roms = {kind: os.path.join(scratch, kind + ".gba")
                     for _id, kind, _role in PARITY_ROWS}
        result: Dict[str, Any] = {}
        for user in USER_CANDIDATES:
            result = _controls_pass(session, user, root, host_runner, decoy_mode, scratch,
                                    host_roms)
            if _first_failure(result["rows"]) != "decoy-readable" or user != USER_CANDIDATES[0]:
                break
        return _controls_receipt(build_receipt, result["rows"], result["user"],
                                 result["identity"], result["sensitivity"],
                                 result["inspect_code"], result["parity"],
                                 result.get("real_observed"))
    finally:
        session.remove_all()
        shutil.rmtree(scratch, ignore_errors=True)


def observation_fields(receipt: Dict[str, Any]) -> Dict[str, Any]:
    """The identity and controls fields of a plan 02 observation, from a controls receipt."""
    reason = receipt["blocked_reason"]
    if reason in NO_BUILD_REASONS:
        keys: Tuple[str, ...] = ()
    else:
        keys = ("build_commit", "base_image_digest", "task_image_id", "binary_sha256",
                "toolchain")
    identity = {key: receipt["identity"][key] for key in keys
                if receipt["identity"].get(key, NR) != NR}
    if keys and receipt["container_user"] != NR:
        identity["container_user"] = receipt["container_user"]
    return {"blocked_reason": None if reason == "none" else reason, "identity": identity,
            "controls": [dict(row) for row in receipt["rows"]]}


def command_controls(args: argparse.Namespace) -> int:
    root = Path(args.private_root)
    if RECEIPT_NAME.match(args.receipt_name) is None or \
            RECEIPT_NAME.match(args.build_receipt) is None:
        raise refuse("controls-receipt-invalid", "receipt names must be plain file names")
    if not root.parent.is_dir():
        raise refuse("private-evidence-missing", "the private evidence root is not available")
    try:
        mode = int(args.decoy_mode, 8)
    except ValueError:
        raise refuse("decoy-mode-invalid", "the decoy mode must be an octal number")
    try:
        build_receipt = json.loads((root / args.build_receipt).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise refuse("build-receipt-invalid", "the build receipt could not be read")
    if not os.access(args.host_runner, os.X_OK):
        raise refuse("host-runner-missing", "the host runner is not an executable file")
    root.mkdir(mode=0o700, exist_ok=True)
    receipt = run_controls(DockerClient(args.docker), build_receipt, root, args.host_runner,
                           mode)
    _write_private(root / args.receipt_name, _receipt_bytes(receipt))
    if receipt["outcome"] == "pass":
        print("controls-outcome: pass user=%s" % receipt["container_user"])
    else:
        print("controls-outcome: blocked reason=%s user=%s"
              % (receipt["blocked_reason"], receipt["container_user"]))
    return 0


# ---- run: ROM guard, blocking pre-launch gate ---------------------------------------------

ROM_DIR = "private/owner-roms/gameplay-test"
ROM_FILENAME = OWNER_FILE_NAME
ROM_REL = ROM_DIR + "/" + ROM_FILENAME
ROM_MIN_SIZE = 0xC0
ROM_MAX_SIZE = 32 * 1024 * 1024
PRELAUNCH_SCHEMA = "gamebloke.phase44-prelaunch/1"
BINARY_INPUT_PATHS = ("src", "include", "runner", "CMakeLists.txt", "CMakePresets.json",
                      "cmake", "third_party", "scripts/golden-sun")
ATTEMPT_SPECS = (("attempt-1", 0, 0), ("attempt-2", 4, 64), ("attempt-3", 14, 65536))
ATTEMPT_TIMEOUT = 300.0
OBSERVATION_SCHEMA = _trace.OBSERVATION_SCHEMA


def _not_authorized(detail: str) -> TraceError:
    return refuse("rom-not-authorized", detail)


def validate_rom_path(repo_root: Any, text: Any) -> str:
    """The absolute path of the one authorized file, by exact name and lstat only.

    The text must equal the authorized repo-relative path; every other spelling (another
    name, extension, subdirectory, dot-dot, absolute path) is refused without looking at
    the file system. Existing path components are lstat-ed by exact name: a symlink or a
    non-regular final component is refused. A missing file is allowed here (the gate
    decides rom-missing after the controls). Nothing is opened, listed or matched.
    """
    if not isinstance(text, str) or text != ROM_REL:
        raise _not_authorized("the ROM must be the one authorized file")
    root = os.path.realpath(str(repo_root))
    current = root
    parts = ROM_REL.split("/")
    for index, part in enumerate(parts):
        current = os.path.join(current, part)
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            break
        except OSError:
            raise _not_authorized("the ROM location could not be checked")
        if stat.S_ISLNK(info.st_mode):
            raise _not_authorized("a path component is a symbolic link")
        last = index == len(parts) - 1
        if last and not stat.S_ISREG(info.st_mode):
            raise _not_authorized("the ROM is not a regular file")
        if not last and not stat.S_ISDIR(info.st_mode):
            raise _not_authorized("a path component is not a directory")
    return os.path.join(root, *parts)


def stat_rom(path: str) -> Optional[Dict[str, Any]]:
    """lstat only: size, permission bits and mtime_ns; None when the path is absent."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        raise refuse("rom-stat-failed", "the ROM could not be checked")
    size = info.st_size
    return {"size": size, "mode": stat.S_IMODE(info.st_mode), "mtime_ns": info.st_mtime_ns,
            "dev": info.st_dev, "ino": info.st_ino,
            "size_plausible": ROM_MIN_SIZE <= size <= ROM_MAX_SIZE and size % 2 == 0}


def binary_inputs_changed(build_commit: str, repo_root: Any = None) -> bool:
    """True when binary-relevant paths differ between the build commit and HEAD."""
    if not isinstance(build_commit, str) or COMMIT_RE.match(build_commit) is None:
        raise refuse("build-receipt-invalid", "the build commit is not a full hash")
    repo = REPO_ROOT if repo_root is None else repo_root
    status, out = _git(repo, ["diff", "--name-only", build_commit, "HEAD", "--"]
                       + list(BINARY_INPUT_PATHS))
    if status != 0:
        return True
    return bool(out.strip())


def _not_run_rows() -> List[Dict[str, str]]:
    return [_not_run_row(control_id) for control_id in CONTROL_IDS]


def blocked_observation(reason: str, identity: Dict[str, str],
                        rows: Sequence[Dict[str, str]]) -> Dict[str, Any]:
    return {"schema": OBSERVATION_SCHEMA, "outcome": "blocked", "blocked_reason": reason,
            "identity": dict(identity), "controls": [dict(row) for row in rows],
            "attempts": [], "cleanup": "pending"}


def finalize_cleanup(observation: Dict[str, Any]) -> Dict[str, Any]:
    """A copy with a pending cleanup replaced by what the later cleanup step will have done."""
    done = json.loads(json.dumps(observation))
    if done.get("cleanup") == "pending":
        built = isinstance(done.get("identity"), dict) and \
            bool(done["identity"].get("task_image_id"))
        done["cleanup"] = "image-removed" if built else "nothing-created"
    return done


def _image_built(observation: Dict[str, Any]) -> bool:
    identity = observation.get("identity")
    value = identity.get("task_image_id") if isinstance(identity, dict) else None
    return isinstance(value, str) and IMAGE_ID_RE.match(value) is not None


def finalize_observation(observation: Any, receipt: Any) -> Dict[str, Any]:
    """A copy whose pending cleanup is replaced by the recorded state, or a refusal."""
    if not isinstance(observation, dict):
        raise refuse("observation-malformed", "the observation must be an object")
    if observation.get("cleanup") != "pending":
        raise refuse("cleanup-mismatch", "the observation cleanup is not pending")
    built = _image_built(observation)
    done = json.loads(json.dumps(observation))
    if receipt is None:
        if built:
            raise refuse("cleanup-incomplete", "a task image id is recorded; a receipt is required")
        done["cleanup"] = "nothing-created"
        return done
    if not isinstance(receipt, dict):
        raise refuse("cleanup-incomplete", "the cleanup receipt must be an object")
    removed = receipt.get("containers_removed")
    if receipt.get("clean") is not True or receipt.get("failed") != [] \
            or receipt.get("leftovers") != [] \
            or not isinstance(receipt.get("image_removed"), bool) \
            or not isinstance(removed, int) or isinstance(removed, bool):
        raise refuse("cleanup-incomplete", "the cleanup receipt is not clean")
    if built:
        if receipt["image_removed"] is not True:
            raise refuse("cleanup-incomplete", "the recorded task image was not removed")
        done["cleanup"] = "image-removed"
        return done
    if receipt["image_removed"] or removed:
        raise refuse("cleanup-mismatch", "resources were removed but the identity records none")
    done["cleanup"] = "nothing-created"
    return done


def command_finalize_observation(args: argparse.Namespace) -> int:
    if bool(args.cleanup_receipt) == bool(args.nothing_created):
        raise refuse("cleanup-incomplete", "give exactly one of the receipt or --nothing-created")
    obs = _load_observation(args.observation)
    receipt = None
    if args.cleanup_receipt:
        receipt = _load_observation(args.cleanup_receipt)
    elif _image_built(obs if isinstance(obs, dict) else {}):
        raise refuse("cleanup-incomplete", "--nothing-created with a recorded task image id")
    done = finalize_observation(obs, receipt)
    _trace.validate_record(_trace.render_record(done))
    _write_private(Path(args.out), (json.dumps(done, sort_keys=True, indent=2) + "\n").encode(
        "utf-8"), "observation-exists")
    print("finalize-observation ok")
    return 0


def _valid_receipt_identity(receipt: Any) -> Dict[str, str]:
    """build_commit and base_image_digest of a build receipt when they hold real values."""
    out: Dict[str, str] = {}
    if isinstance(receipt, dict):
        commit, digest = receipt.get("build_commit"), receipt.get("base_image_digest")
        if isinstance(commit, str) and COMMIT_RE.match(commit):
            out["build_commit"] = commit
        if isinstance(digest, str) and re.match(r"^sha256:[0-9a-f]{64}$", digest):
            out["base_image_digest"] = digest
    return out


def _gate_blocked(reason: str, identity: Dict[str, str], rows: Sequence[Dict[str, str]],
                  rom_stat: Optional[Dict[str, Any]], user: str = NR,
                  image_id: str = NR) -> Dict[str, Any]:
    return {"ok": False, "reason": reason, "observation": blocked_observation(
        reason, identity, rows), "rom_stat": rom_stat, "user": user, "image_id": image_id}


def run_gate(client: DockerClient, build_receipt: Any, private_root: Any, repo_root: Any,
             rom_text: Any, host_runner: Any) -> Dict[str, Any]:
    """The blocking pre-launch gate: every failure is a recorded blocked outcome.

    No ROM path reaches any docker argument here: the controls use decoys only. The result
    is {"ok": False, "observation": blocked observation, ...} or {"ok": True, "ready": ...}.
    image-stale is the one refusal: the answer to a stale image is to rebuild.
    """
    rom_path = validate_rom_path(repo_root, rom_text)
    rom_stat = stat_rom(rom_path)
    mode = 0o600 if rom_stat is None else rom_stat["mode"] & 0o755
    if not client.available():
        return _gate_blocked("docker-unavailable", {}, _not_run_rows(), rom_stat)
    usable = True
    try:
        _check_build_receipt(build_receipt)
    except TraceError:
        usable = False
    if not usable:
        recorded = build_receipt.get("blocked_reason") if isinstance(build_receipt, dict) \
            and build_receipt.get("outcome") == "blocked" else None
        reason = recorded if recorded in NO_BUILD_REASONS else "image-build-failed"
        identity = _valid_receipt_identity(build_receipt) if reason == "image-build-failed" \
            else {}
        return _gate_blocked(reason, identity, _not_run_rows(), rom_stat)
    known = _valid_receipt_identity(build_receipt)
    if _image_id(client, build_receipt["task_image_ref"]) != build_receipt["task_image_id"]:
        return _gate_blocked("image-build-failed", known, _not_run_rows(), rom_stat)
    if binary_inputs_changed(build_receipt["build_commit"], repo_root):
        raise refuse("image-stale", "binary inputs changed since the image was built; rebuild")
    receipt = run_controls(client, build_receipt, private_root, host_runner, mode)
    fields = observation_fields(receipt)
    if receipt["outcome"] != "pass":
        return _gate_blocked(receipt["blocked_reason"], fields["identity"], fields["controls"],
                             rom_stat, receipt["container_user"],
                             build_receipt["task_image_id"])
    if rom_stat is None:
        return _gate_blocked("rom-missing", fields["identity"], fields["controls"], rom_stat,
                             receipt["container_user"], build_receipt["task_image_id"])
    ready = {"image_ref": build_receipt["task_image_ref"],
             "image_id": build_receipt["task_image_id"], "user": receipt["container_user"],
             "rom_path": rom_path, "rom_stat": rom_stat, "identity": fields["identity"],
             "controls": fields["controls"]}
    return {"ok": True, "reason": "none", "ready": ready, "rom_stat": rom_stat,
            "user": receipt["container_user"], "image_id": build_receipt["task_image_id"]}


def _rom_summary(rom_stat: Optional[Dict[str, Any]]) -> Any:
    if rom_stat is None:
        return None
    return {key: rom_stat[key] for key in ("size", "mode", "mtime_ns")}


def prelaunch_doc(gate: Dict[str, Any]) -> Dict[str, Any]:
    return {"schema": PRELAUNCH_SCHEMA, "outcome": "pass" if gate["ok"] else "blocked",
            "blocked_reason": gate["reason"], "container_user": gate["user"],
            "task_image_id": gate["image_id"], "rom": _rom_summary(gate["rom_stat"])}


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _name_ok(value: Any) -> bool:
    return isinstance(value, str) and RECEIPT_NAME.match(value) is not None


def _gate_status_line(gate: Dict[str, Any]) -> str:
    if gate["ok"]:
        return "gate-outcome: ready"
    return "gate-outcome: blocked reason=%s" % gate["reason"]


def execute_run(client: DockerClient, args: argparse.Namespace) -> int:
    """The run subcommand body; the client is injected so tests use the stub transport."""
    for value in (args.build_receipt, args.prelaunch_name, args.observation_name,
                  args.evidence_dir):
        if not _name_ok(value):
            raise refuse("run-name-invalid", "file and directory names must be plain names")
    repo_root = Path(args.repo_root)
    validate_rom_path(repo_root, args.rom)
    root = Path(args.private_root)
    if not root.parent.is_dir():
        raise refuse("private-evidence-missing", "the private evidence root is not available")
    if not callable(args.host_runner) and not os.access(args.host_runner, os.X_OK):
        raise refuse("host-runner-missing", "the host runner is not an executable file")
    prelaunch_path = root / args.prelaunch_name
    observation_path = root / args.observation_name
    if args.gate_only:
        if os.path.lexists(str(prelaunch_path)):
            raise refuse("evidence-exists", "the prelaunch receipt already exists")
    elif os.path.lexists(str(observation_path)):
        raise refuse("evidence-exists", "the observation file already exists")
    root.mkdir(mode=0o700, exist_ok=True)
    build_receipt = _read_json(root / args.build_receipt)
    gate = run_gate(client, build_receipt, root, repo_root, args.rom, args.host_runner)
    doc = prelaunch_doc(gate)
    if args.gate_only:
        _write_private(prelaunch_path, _receipt_bytes(doc), "evidence-exists")
        if not gate["ok"]:
            _write_private(observation_path, _receipt_bytes(gate["observation"]),
                           "evidence-exists")
        print(_gate_status_line(gate))
        return 0
    if os.path.lexists(str(prelaunch_path)):
        if _read_json(prelaunch_path) != doc:
            raise refuse("prelaunch-mismatch", "the gate result differs from the receipt")
    else:
        _write_private(prelaunch_path, _receipt_bytes(doc), "evidence-exists")
    if not gate["ok"]:
        _write_private(observation_path, _receipt_bytes(gate["observation"]),
                       "evidence-exists")
        print("run-outcome: blocked reason=%s" % gate["reason"])
        return 0
    return complete_run(client, args, root, gate["ready"], observation_path)


class RomModifiedError(TraceError):
    """The authorized file changed while the run was in progress (distinct exit status)."""

    exit_code = 3


def _write_evidence(path: Path, data: bytes) -> str:
    _write_private(path, data, "evidence-exists")
    return _trace.sha_bytes(data)


def run_attempts(client: DockerClient, ready: Dict[str, Any], evidence: Path) -> Dict[str, Any]:
    """Run the three attempts; returns attempts, a blocked reason or None, cleanup status.

    Each container is created from the one invariant argument list with the validated file
    as the only mount source, inspected BEFORE it starts, started once and removed.
    """
    session = _Session(client, {"task_image_ref": ready["image_ref"],
                                "task_image_id": ready["image_id"]})
    items: List[Dict[str, Any]] = []
    blocked: Optional[str] = None
    removal_failed = False
    user, rom_path = ready["user"], ready["rom_path"]
    try:
        for number, (role, mask, capacity) in enumerate(ATTEMPT_SPECS, 1):
            name = session.name(role)
            command = attempt_wrapper(mask, capacity, ATTEMPT_FRAMES, ROM_DST)
            _recheck_rom(ready)
            session.create(create_argv(name, ready["image_ref"], rom_path, user, command))
            try:
                if session.inspect_code(name, user, rom_path) is not None:
                    blocked = "inspect-mismatch"
                    break
                try:
                    out = session.start(name)
                except TraceError as exc:
                    if exc.code == "docker-timeout":
                        try:
                            client.run(["kill", name], 60.0)
                        except TraceError:
                            pass
                        raise refuse("run-timeout", "an attempt exceeded its time bound")
                    raise
            finally:
                if not session.remove(name):
                    removal_failed = True
            json_part, trace_part, _status = split_attempt_output(out)
            observed = observe_attempt(json_part, trace_part if mask else None)
            stem = "attempt-%d" % number
            stdout_sha = _write_evidence(evidence / (stem + ".json"), json_part)
            trace_sha = _write_evidence(evidence / (stem + ".trace.jsonl"), trace_part)
            items.append({"n": number, "tool": _trace.ATTEMPT_TOOLS[number - 1],
                          "role": _trace.ATTEMPT_ROLES[number - 1], "observed": observed,
                          "stdout_sha256": stdout_sha,
                          "trace_sha256": trace_sha if mask else None})
            first = observed["attempt"]
            if number == 1:
                if _trace.open_failure(first):
                    blocked = _trace.open_failure_reason(first)
                    if blocked is None:
                        raise refuse("attempt-open-failure", "the file was not opened and "
                                     "the reason is not one of the mapped reasons")
                    items = []
                    break
                if first["refusal_code"] is not None:
                    break
    finally:
        session.remove_all()
    return {"attempts": items, "blocked": blocked, "removal_failed": removal_failed}


def assemble_observation(ready: Dict[str, Any], attempts: List[Dict[str, Any]],
                         record_digest: bool) -> Dict[str, Any]:
    """The executed plan 02 observation: parsed values and digests, never trace values."""
    policy = "record" if record_digest and \
        attempts[0]["observed"]["attempt"]["rom_sha256"] is not None else "omit"
    identity = dict(ready["identity"])
    identity["rom_sha256_policy"] = policy
    return {"schema": OBSERVATION_SCHEMA, "outcome": "executed", "blocked_reason": None,
            "identity": identity, "controls": [dict(row) for row in ready["controls"]],
            "attempts": attempts, "cleanup": "pending"}


def _rom_changed(before: Dict[str, Any], after: Optional[Dict[str, Any]]) -> bool:
    return after is None or after["size"] != before["size"] or \
        after["mtime_ns"] != before["mtime_ns"] or after["mode"] != before["mode"] or \
        any(key in before and before[key] != after.get(key) for key in ("dev", "ino"))


def _recheck_rom(ready: Dict[str, Any]) -> None:
    """Re-lstat the validated path immediately before a container could mount it."""
    rom_path = ready["rom_path"]
    suffix = "/" + ROM_REL
    if rom_path.endswith(suffix):
        validate_rom_path(rom_path[:-len(suffix)], ROM_REL)
    if _rom_changed(ready["rom_stat"], stat_rom(rom_path)):
        raise RomModifiedError("rom-modified", "the authorized file changed during the run")


def _write_observation(path: Path, observation: Dict[str, Any]) -> None:
    _write_private(path, (_trace.canonical(observation) + "\n").encode("utf-8"),
                   "evidence-exists")


def complete_run(client: DockerClient, args: argparse.Namespace, root: Path,
                 ready: Dict[str, Any], observation_path: Path) -> int:
    evidence = root / args.evidence_dir
    try:
        os.mkdir(str(evidence), 0o700)
    except FileExistsError:
        raise refuse("evidence-exists", "the evidence directory already exists")
    except OSError as exc:
        raise refuse("evidence-write-failed", "evidence directory: %s" % exc.strerror)
    outcome = run_attempts(client, ready, evidence)
    if _rom_changed(ready["rom_stat"], stat_rom(ready["rom_path"])):
        raise RomModifiedError("rom-modified", "the authorized file changed during the run")
    suffix = " cleanup-pending" if outcome["removal_failed"] else ""
    if outcome["blocked"] is not None:
        _write_observation(observation_path, blocked_observation(
            outcome["blocked"], ready["identity"], ready["controls"]))
        print("run-outcome: blocked reason=%s%s" % (outcome["blocked"], suffix))
        return 0
    observed = [item["observed"] for item in outcome["attempts"]]
    mismatch = _trace.check_attempts(observed)
    if mismatch is not None:
        raise refuse(mismatch, "the attempts disagree")
    driver = _trace.needs_driver(observed)
    _write_observation(observation_path, assemble_observation(
        ready, outcome["attempts"], bool(args.record_rom_digest)))
    print("run-outcome: executed needs-driver=%s%s" % ("yes" if driver else "no", suffix))
    return 0


def _load_observation(path: str) -> Any:
    raw = _trace.read_regular(Path(path), STDOUT_LIMIT, "observation file")
    return _trace.strict_json_bytes(raw, STDOUT_LIMIT, "observation")


def command_needs_driver(args: argparse.Namespace) -> int:
    obs = _load_observation(args.observation)
    attempts = obs.get("attempts") if isinstance(obs, dict) else None
    if not isinstance(attempts, list):
        raise refuse("observation-malformed", "attempts must be a list")
    if not attempts:
        print("no")
        return 0
    try:
        observed = [item["observed"] for item in attempts]
    except (KeyError, TypeError):
        raise refuse("observation-malformed", "an attempt lacks the observed object")
    print("yes" if _trace.needs_driver(observed) else "no")
    return 0


def command_check_observation(args: argparse.Namespace) -> int:
    obs = _load_observation(args.observation)
    if not isinstance(obs, dict):
        raise refuse("observation-malformed", "the observation must be an object")
    _trace.validate_record(_trace.render_record(finalize_cleanup(obs)))
    print("check-observation ok")
    return 0


def command_run(args: argparse.Namespace) -> int:
    return execute_run(DockerClient(args.docker), args)


def _add_run_arguments(run: Any) -> None:
    run.add_argument("--docker", default="docker", help="docker executable")
    run.add_argument("--private-root", default=PRIVATE_ROOT)
    run.add_argument("--repo-root", default=str(REPO_ROOT))
    run.add_argument("--rom", default=ROM_REL)
    run.add_argument("--build-receipt", default="build.json")
    run.add_argument("--prelaunch-name", default="controls-prelaunch.json")
    run.add_argument("--observation-name", default="observation.json")
    run.add_argument("--evidence-dir", default="evidence")
    run.add_argument("--host-runner", default="build/ci/gamebloke-run")
    run.add_argument("--record-rom-digest", action="store_true",
                     help="record the runner-reported ROM digest in the tracked record")
    run.add_argument("--gate-only", action="store_true",
                     help="run the pre-launch gate only and write the prelaunch receipt")
    run.set_defaults(handler=command_run)


def register_commands(subparsers: Any) -> Tuple[str, ...]:
    """Add the private-dependent subcommands; return their names."""
    build = subparsers.add_parser(
        "build", help="build the task image from a clean clone snapshot and record a receipt")
    build.add_argument("--docker", default="docker", help="docker executable")
    build.add_argument("--private-root", default=PRIVATE_ROOT)
    build.add_argument("--receipt-name", default="build.json")
    build.set_defaults(handler=command_build)
    controls = subparsers.add_parser(
        "controls", help="run the decoy controls, sensitivity probes and parity check")
    controls.add_argument("--docker", default="docker", help="docker executable")
    controls.add_argument("--private-root", default=PRIVATE_ROOT)
    controls.add_argument("--build-receipt", default="build.json")
    controls.add_argument("--receipt-name", default="controls.json")
    controls.add_argument("--host-runner", default="build/ci/gamebloke-run")
    controls.add_argument("--decoy-mode", default="600", help="octal mode of the decoy file")
    controls.set_defaults(handler=command_controls)
    clean = subparsers.add_parser(
        "cleanup", help="remove only task-named containers and the task image")
    clean.add_argument("--docker", default="docker", help="docker executable")
    clean.add_argument("--private-root", default=PRIVATE_ROOT)
    clean.add_argument("--receipt-name", default="cleanup.json")
    clean.add_argument("--image", help="task image reference to remove")
    clean.set_defaults(handler=command_cleanup)
    _add_run_arguments(subparsers.add_parser(
        "run", help="run the pre-launch gate and the three attempts on the authorized file"))
    needs = subparsers.add_parser(
        "needs-driver", help="print yes or no: does the evidence call for the conditional driver")
    needs.add_argument("--observation", required=True)
    needs.set_defaults(handler=command_needs_driver)
    check = subparsers.add_parser(
        "check-observation", help="validate an observation in memory; writes nothing")
    check.add_argument("--observation", required=True)
    check.set_defaults(handler=command_check_observation)
    fin = subparsers.add_parser(
        "finalize-observation",
        help="replace the pending cleanup of an observation with the recorded state")
    fin.add_argument("--observation", required=True)
    fin.add_argument("--cleanup-receipt")
    fin.add_argument("--nothing-created", action="store_true")
    fin.add_argument("--out", required=True)
    fin.set_defaults(handler=command_finalize_observation)
    return ("cleanup", "build", "controls", "run")
