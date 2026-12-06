#!/usr/bin/env python3
"""Offline docker stub for the Phase 44 container tests (no daemon, no network).

handle(args, state_dir, scenario, env) answers one docker command from recorded state and
appends one JSON line per call to log.jsonl. Only the small allow-listed command set the
Phase 44 helper uses is understood; prune, system and every other subcommand return 97.
The control lines printed by "start -a" are derived from the recorded create arguments, so
a weakened (sensitivity) container reports that a probe succeeds, as a real one would.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

CONTROL_ROWS = (
    "mount-write-denied", "sibling-sav-denied", "sibling-srm-denied", "rootfs-write-denied",
    "tmp-write-denied", "network-denied", "shm-absent", "scratch-writable", "decoy-readable")
SCENARIOS = (
    "ok", "docker-down", "base-missing", "pull-fail", "build-fail", "inspect-rw", "bind-rw",
    "net-bridge", "mount-write-ok", "network-open", "unreadable", "shm-present",
    "sensitivity-vacuous", "rom-touch")
VALUE_OPTIONS = ("--name", "--label", "--network", "--ipc", "--cap-drop", "--cap-add",
                 "--pull", "--security-opt", "--pids-limit", "--cpus", "--memory", "--log-driver",
                 "--user", "--tmpfs", "--mount", "--pid")
FLAG_OPTIONS = ("--read-only", "--privileged")
KNOWN = ("version", "image", "pull", "build", "create", "inspect", "start", "rm", "rmi", "ps",
         "images", "kill")
REFUSED_STATUS = 97
TASK_REPO = "gamebloke-golden-sun-runner"


def image_id(ref: str) -> str:
    return "sha256:" + hashlib.sha256(ref.encode("utf-8")).hexdigest()


def container_id(name: str) -> str:
    return hashlib.sha256(("container:" + name).encode("utf-8")).hexdigest()


def _load(state_dir: Path) -> Dict[str, Any]:
    path = state_dir / "state.json"
    if not path.exists():
        return {"containers": {}, "images": {}, "base_present": None, "foreign": None}
    return json.loads(path.read_text(encoding="utf-8"))


def _save(state_dir: Path, state: Dict[str, Any]) -> None:
    (state_dir / "state.json").write_text(json.dumps(state, sort_keys=True), encoding="utf-8")


def _log(state_dir: Path, args: Sequence[str], scenario: str) -> None:
    with open(str(state_dir / "log.jsonl"), "a", encoding="utf-8") as stream:
        stream.write(json.dumps({"args": list(args), "scenario": scenario}) + "\n")


def read_log(state_dir: Path) -> List[Dict[str, Any]]:
    path = Path(state_dir) / "log.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def parse_create(args: Sequence[str]) -> Dict[str, Any]:
    """Parse the argument list after the create subcommand into a small description."""
    out: Dict[str, Any] = {"labels": {}, "cap_drop": [], "cap_add": [], "security_opt": [],
                           "readonly": False, "privileged": False, "mounts": [],
                           "tmpfs": {}, "network": "default", "ipc": "private",
                           "user": "", "name": "", "pids": 0, "memory": 0, "nano_cpus": 0,
                           "log_driver": "json-file", "image": "", "command": []}
    index = 0
    items = list(args)
    while index < len(items):
        item = items[index]
        if item in FLAG_OPTIONS:
            if item == "--read-only":
                out["readonly"] = True
            else:
                out["privileged"] = True
            index += 1
            continue
        if item in VALUE_OPTIONS:
            value = items[index + 1] if index + 1 < len(items) else ""
            index += 2
            if item == "--name":
                out["name"] = value
            elif item == "--label":
                key, _sep, val = value.partition("=")
                out["labels"][key] = val
            elif item == "--network":
                out["network"] = value
            elif item == "--ipc":
                out["ipc"] = value
            elif item == "--cap-drop":
                out["cap_drop"].append(value)
            elif item == "--cap-add":
                out["cap_add"].append(value)
            elif item == "--security-opt":
                out["security_opt"].append(value)
            elif item == "--pids-limit":
                out["pids"] = int(value)
            elif item == "--cpus":
                out["nano_cpus"] = int(float(value) * 1000000000)
            elif item == "--memory":
                out["memory"] = _memory_bytes(value)
            elif item == "--log-driver":
                out["log_driver"] = value
            elif item == "--user":
                out["user"] = value
            elif item == "--tmpfs":
                target, _sep, opts = value.partition(":")
                out["tmpfs"][target] = opts
            elif item == "--mount":
                out["mounts"].append(_parse_mount(value))
            continue
        out["image"] = item
        out["command"] = items[index + 1:]
        break
    return out


def _memory_bytes(text: str) -> int:
    match = re.match(r"^([0-9]+)([kmg]?)$", text)
    if match is None:
        return 0
    return int(match.group(1)) * {"": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}[match.group(2)]


def _parse_mount(text: str) -> Dict[str, Any]:
    fields = next(csv.reader(io.StringIO(text)))
    mount: Dict[str, Any] = {"type": "", "src": "", "dst": "", "readonly": False}
    for field in fields:
        if field == "readonly":
            mount["readonly"] = True
        elif field.startswith("type="):
            mount["type"] = field[5:]
        elif field.startswith("src="):
            mount["src"] = field[4:]
        elif field.startswith("dst="):
            mount["dst"] = field[4:]
    return mount


def inspect_document(desc: Mapping[str, Any], scenario: str) -> Dict[str, Any]:
    """Build the one-element docker inspect document for a recorded create description."""
    readonly = bool(desc["readonly"]) and scenario != "inspect-rw"
    network = "bridge" if scenario == "net-bridge" else desc["network"]
    mounts: List[Dict[str, Any]] = []
    for mount in desc["mounts"]:
        rw = (not mount["readonly"]) or scenario == "bind-rw"
        mounts.append({"Type": mount["type"], "Source": mount["src"],
                       "Destination": mount["dst"], "RW": rw})
    for target in sorted(desc["tmpfs"]):
        mounts.append({"Type": "tmpfs", "Source": "", "Destination": target, "RW": True})
    return {
        "Id": container_id(desc["name"]),
        "Name": "/" + desc["name"],
        "Image": image_id(desc["image"]),
        "Config": {"User": desc["user"], "Labels": dict(desc["labels"])},
        "HostConfig": {
            "ReadonlyRootfs": readonly, "NetworkMode": network, "IpcMode": desc["ipc"],
            "Privileged": bool(desc["privileged"]), "CapDrop": list(desc["cap_drop"]) or None,
            "CapAdd": list(desc["cap_add"]) or None,
            "SecurityOpt": list(desc["security_opt"]) or None, "PidsLimit": desc["pids"],
            "Memory": desc["memory"], "NanoCpus": desc["nano_cpus"],
            "LogConfig": {"Type": desc["log_driver"]}, "Tmpfs": dict(desc["tmpfs"]),
            "Binds": None,
            "Mounts": [{"Type": m["type"], "Target": m["dst"], "ReadOnly": m["readonly"]}
                       for m in desc["mounts"]],
        },
        "Mounts": mounts,
    }


def control_lines(desc: Mapping[str, Any], scenario: str) -> List[str]:
    """Derive the probe results a real container with these create arguments would show."""
    readonly_root = bool(desc["readonly"])
    mount_ro = all(m["readonly"] for m in desc["mounts"]) and bool(desc["mounts"])
    net_none = desc["network"] == "none"
    ipc_none = desc["ipc"] == "none"
    observed = {
        "mount-write-denied": "denied" if mount_ro else "ok",
        "sibling-sav-denied": "denied" if readonly_root else "ok",
        "sibling-srm-denied": "denied" if readonly_root else "ok",
        "rootfs-write-denied": "denied" if readonly_root else "ok",
        "tmp-write-denied": "denied" if readonly_root else "ok",
        "network-denied": "denied" if net_none else "ok",
        "shm-absent": "denied" if ipc_none else "ok",
        "scratch-writable": "ok",
        "decoy-readable": "ok",
    }
    if scenario == "mount-write-ok":
        observed["mount-write-denied"] = "ok"
    if scenario == "network-open":
        observed["network-denied"] = "ok"
    if scenario == "unreadable":
        observed["decoy-readable"] = "denied"
    if scenario == "shm-present":
        observed["shm-absent"] = "ok"
    if scenario == "sensitivity-vacuous":
        for key in CONTROL_ROWS[:7]:
            observed[key] = "denied"
    lines = ["control %s %s" % (key, observed[key]) for key in CONTROL_ROWS]
    lines.append("identity binary_sha256 " + hashlib.sha256(b"stub-binary").hexdigest())
    lines.append("identity toolchain cmake=3.0;gcc=13;arch=aarch64")
    return lines


def _role_of(name: str) -> str:
    match = re.match(r"^gamebloke-golden-sun-(.+)-[0-9]+-[0-9]+$", name)
    return match.group(1) if match else ""


def _find(state: Mapping[str, Any], ref: str) -> Optional[str]:
    containers = state["containers"]
    if ref in containers:
        return ref
    for name, item in containers.items():
        if item["id"] == ref:
            return name
    return None


def _image_present(state: Mapping[str, Any], ref: str) -> bool:
    if ref in state["images"]:
        return True
    for known in state["images"]:
        if image_id(known) == ref:
            return True
    if ref.startswith(TASK_REPO):
        return False
    return bool(state["base_present"])


def _foreign(state: Dict[str, Any], env: Mapping[str, str]) -> List[str]:
    if state["foreign"] is None:
        text = env.get("GBL_STUB_FOREIGN", "")
        state["foreign"] = [n for n in text.split(",") if n]
    return state["foreign"]


def _text(lines: Sequence[str]) -> bytes:
    return ("".join(line + "\n" for line in lines)).encode("utf-8")


def _json(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True) + "\n").encode("utf-8")


def handle(args: Sequence[str], state_dir: Path, scenario: str,
           env: Mapping[str, str]) -> Tuple[int, bytes]:
    """Answer one docker command; returns exit status and stdout bytes."""
    state_dir = Path(state_dir)
    args = list(args)
    _log(state_dir, args, scenario)
    if not args or args[0] not in KNOWN:
        return REFUSED_STATUS, b""
    if scenario == "docker-down":
        return 1, b""
    state = _load(state_dir)
    if state["base_present"] is None:
        state["base_present"] = scenario != "base-missing"
    _foreign(state, env)
    status, out = _dispatch(args, state, scenario, env)
    _save(state_dir, state)
    return status, out


def _dispatch(args: List[str], state: Dict[str, Any], scenario: str,
              env: Mapping[str, str]) -> Tuple[int, bytes]:
    sub = args[0]
    if sub == "version":
        return 0, b"29.5.2\n"
    if sub == "image":
        if len(args) != 3 or args[1] != "inspect":
            return REFUSED_STATUS, b""
        ref = args[2]
        if not _image_present(state, ref):
            return 1, b""
        entry = state["images"].get(ref, {"labels": {}})
        doc = {"Id": image_id(ref), "RepoTags": [ref] if ref in state["images"] else [],
               "RepoDigests": [] if ref in state["images"] else [ref],
               "Config": {"Labels": dict(entry.get("labels", {}))}}
        return 0, _json([doc])
    if sub == "pull":
        if scenario == "pull-fail":
            return 1, b""
        state["base_present"] = True
        return 0, b"pulled\n"
    if sub == "build":
        if scenario == "build-fail":
            return 1, b""
        tag, labels = "", {}
        for index, item in enumerate(args):
            if item == "-t" and index + 1 < len(args):
                tag = args[index + 1]
            if item == "--label" and index + 1 < len(args):
                key, _sep, val = args[index + 1].partition("=")
                labels[key] = val
        if not tag:
            return 1, b""
        state["images"][tag] = {"labels": labels}
        return 0, (image_id(tag) + "\n").encode("utf-8")
    if sub == "create":
        desc = parse_create(args[1:])
        name = desc["name"]
        if not name or name in state["containers"] or not _image_present(state, desc["image"]):
            return 1, b""
        state["containers"][name] = {"id": container_id(name), "desc": desc, "started": False}
        return 0, (container_id(name) + "\n").encode("utf-8")
    if sub == "inspect":
        if len(args) != 2:
            return REFUSED_STATUS, b""
        name = _find(state, args[1])
        if name is None:
            if args[1] in state["foreign"]:
                return 0, _json([{"Id": container_id(args[1]), "Name": "/" + args[1]}])
            return 1, b""
        return 0, _json([inspect_document(state["containers"][name]["desc"], scenario)])
    if sub == "start":
        names = [a for a in args[1:] if not a.startswith("-")]
        if len(names) != 1:
            return REFUSED_STATUS, b""
        name = _find(state, names[0])
        if name is None:
            return 1, b""
        item = state["containers"][name]
        item["started"] = True
        desc = item["desc"]
        if scenario == "rom-touch":
            for mount in desc["mounts"]:
                try:
                    stamp = os.stat(mount["src"]).st_mtime + 10
                    os.utime(mount["src"], (stamp, stamp))
                except OSError:
                    pass
        if "-a" not in args:
            return 0, b""
        key = "GBL_STUB_OUT_ROLE_" + _role_of(name).upper().replace("-", "_")
        if key in env:
            return 0, Path(env[key]).read_bytes()
        return 0, _text(control_lines(desc, scenario))
    if sub == "rm":
        names = [a for a in args[1:] if not a.startswith("-")]
        status = 0
        for ref in names:
            found = _find(state, ref)
            if found is not None:
                del state["containers"][found]
            elif ref in state["foreign"]:
                state["foreign"].remove(ref)
            else:
                status = 1
        return status, b""
    if sub == "rmi":
        names = [a for a in args[1:] if not a.startswith("-")]
        status = 0
        for ref in names:
            if ref in state["images"]:
                del state["images"][ref]
            else:
                status = 1
        return status, b""
    if sub == "ps":
        needle = ""
        for index, item in enumerate(args):
            if item == "--filter" and index + 1 < len(args) and args[index + 1].startswith("name="):
                needle = args[index + 1][5:]
        names = sorted(state["containers"]) + list(state["foreign"])
        return 0, _text([n for n in names if needle in n])
    if sub == "images":
        lines = []
        for ref in sorted(state["images"]):
            lines.append(ref if ":" in ref else ref + ":latest")
        lines.extend(n + ":latest" for n in state["foreign"])
        return 0, _text(lines)
    if sub == "kill":
        return 0, b""
    return REFUSED_STATUS, b""


class InProcessTransport:
    """Fake transport: call(args, timeout, stdin_bytes) answers through handle."""

    def __init__(self, state_dir: Path, scenario: str = "ok",
                 env: Optional[Mapping[str, str]] = None) -> None:
        self.state_dir = Path(state_dir)
        self.scenario = scenario
        self.env = dict(env or {})

    def call(self, args: Sequence[str], timeout: float,
             stdin_bytes: Optional[bytes]) -> Tuple[int, bytes]:
        return handle(args, self.state_dir, self.scenario, self.env)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    state = os.environ.get("GBL_STUB_STATE", "")
    if not state:
        print("stub: GBL_STUB_STATE is required", file=sys.stderr)
        return 98
    scenario = os.environ.get("GBL_STUB_SCENARIO", "ok")
    if scenario not in SCENARIOS:
        print("stub: unknown scenario", file=sys.stderr)
        return 98
    status, out = handle(args, Path(state), scenario, os.environ)
    sys.stdout.buffer.write(out)
    sys.stdout.buffer.flush()
    return status


if __name__ == "__main__":
    sys.exit(main())
