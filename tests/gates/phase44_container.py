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
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase44_trace as _trace  # noqa: E402  (the same module object main() runs from)
from phase35_benchmark import BenchError, run_bounded  # noqa: E402
from phase44_trace import (  # noqa: E402,F401
    CONTROL_IDS, PRIVATE_ROOT, STDOUT_LIMIT, TRACE_LIMIT, TraceError, observe_attempt, refuse,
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
        "docker", "create", "--name", name,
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
            item in ("no-new-privileges", "no-new-privileges:true") for item in secopt):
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
        if self.transport is not None:
            status, out = self.transport.call(items, timeout, stdin_bytes)
            if len(out) > self.output_limit:
                raise _docker_refusal("docker-output-too-large", "output exceeds the cap")
            return int(status), out
        argv = [self.docker] + items
        if stdin_bytes is None:
            try:
                status, out, _err, _elapsed = run_bounded(
                    argv, timeout=timeout, output_limit=self.output_limit, check=False)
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
        if not name.startswith("/" + NAME_PREFIX):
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


def register_commands(subparsers: Any) -> Tuple[str, ...]:
    """Add the private-dependent subcommands; return their names."""
    clean = subparsers.add_parser(
        "cleanup", help="remove only task-named containers and the task image")
    clean.add_argument("--docker", default="docker", help="docker executable")
    clean.add_argument("--private-root", default=PRIVATE_ROOT)
    clean.add_argument("--receipt-name", default="cleanup.json")
    clean.add_argument("--image", help="task image reference to remove")
    clean.set_defaults(handler=command_cleanup)
    return ("cleanup",)
