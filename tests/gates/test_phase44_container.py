"""Hermetic tests for the Phase 44 container safety envelope.

No private evidence, no Docker daemon and no host runner. Everything runs against the
offline docker stub, in process; only two smoke tests execute the real shell wrapper.
"""
from __future__ import annotations

import ast
import contextlib
import copy
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from typing import Any, Dict, List, Optional

import phase44_container as container
import phase44_docker_stub as stub
import phase44_trace as trace
from phase44_testutil import commit_files, git, make_temp_repo

HERE = Path(__file__).resolve().parent
WRAPPER = HERE / ("phase44_docker" + "_stub" + ".sh")
IMAGE = container.BASE_IMAGE
TASK_IMAGE = container.IMAGE_REPO + ":t1"
NAME = container.container_name("controls", 123, 456)
COMMAND = ["sh", "-c", "true"]
OWNER_LIKE = "Golden Sun (USA, Europe).gba"


class Workspace(unittest.TestCase):
    """Base with a temporary directory per test (no helper methods are tests)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def transport(self, scenario: str = "ok", foreign: str = "",
                  extra: Optional[Dict[str, str]] = None) -> stub.InProcessTransport:
        state = self.tmp / ("state-%d" % len(list(self.tmp.glob("state-*"))))
        state.mkdir()
        env = {"GBL_STUB_FOREIGN": foreign}
        env.update(extra or {})
        return stub.InProcessTransport(state, scenario, env)

    def make_decoy(self, root: Optional[Path] = None, name: str = OWNER_LIKE) -> Path:
        root = root or (self.tmp / "private-root")
        folder = root / "decoy-abc123"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_bytes(b"decoy")
        return path


def mask_args(argv: List[str]) -> List[str]:
    out = list(argv)
    out[out.index("--name") + 1] = "NAME"
    out[out.index("--mount") + 1] = "MOUNT"
    return out


class ContainerArgvTests(Workspace):
    def argv(self, src: str = "/x/decoy-a/" + OWNER_LIKE, user: str = "65534:65534") -> List[str]:
        return container.create_argv(NAME, IMAGE, src, user, COMMAND)

    def test_prefix_and_name(self) -> None:
        argv = self.argv()
        self.assertEqual(argv[:4], ["docker", "create", "--name", NAME])
        self.assertRegex(NAME, r"^gamebloke-golden-sun-[a-z0-9-]+-[0-9]+-[0-9]+$")
        self.assertIsInstance(argv, list)

    def test_invariant_elements(self) -> None:
        argv = self.argv()
        pairs = [("--label", container.PROJECT_LABEL), ("--label", container.TASK_LABEL),
                 ("--network", "none"), ("--ipc", "none"), ("--cap-drop", "ALL"),
                 ("--security-opt", "no-new-privileges"), ("--pids-limit", "64"),
                 ("--pull", "never"),
                 ("--cpus", "2"), ("--memory", "1g"), ("--log-driver", "none"),
                 ("--user", "65534:65534"),
                 ("--tmpfs", "/scratch:rw,noexec,nosuid,nodev,size=64m,mode=1777")]
        for flag, value in pairs:
            index = argv.index(flag)
            self.assertIn(value, [argv[i + 1] for i, a in enumerate(argv) if a == flag], flag)
            self.assertLess(index, len(argv))
        self.assertIn("--read-only", argv)
        self.assertEqual(argv.count("--mount"), 1)
        self.assertEqual(argv[-len(COMMAND):], COMMAND)
        self.assertEqual(argv[-len(COMMAND) - 1], IMAGE)

    def test_forbidden_options_absent(self) -> None:
        argv = self.argv()
        for bad in ("-v", "--volume", "--privileged", "--cap-add", "--device", "--pid"):
            self.assertNotIn(bad, argv)
        mount = argv[argv.index("--mount") + 1]
        self.assertEqual(mount.count("dst="), 1)
        self.assertTrue(mount.endswith("dst=/rom/in.gba,readonly"))

    def test_user_candidates_only(self) -> None:
        self.argv(user="0:0")
        for bad in ("root", "1000:1000", "", "65534"):
            with self.assertRaises(trace.TraceError) as caught:
                self.argv(user=bad)
            self.assertEqual(caught.exception.code, "user-invalid")

    def test_source_with_comma_space_parentheses_is_one_quoted_field(self) -> None:
        src = "/p/decoy-a/" + OWNER_LIKE
        mount = container.mount_arg(src)
        self.assertEqual(mount, 'type=bind,"src=%s",dst=/rom/in.gba,readonly' % src)
        self.assertEqual(stub._parse_mount(mount)["src"], src)

    def test_bad_sources_refused(self) -> None:
        for bad in ('/a/b"c.gba', "/a/b\nc.gba", "/a/b\x00c.gba", "relative.gba", ""):
            with self.assertRaises(trace.TraceError) as caught:
                container.mount_arg(bad)
            self.assertEqual(caught.exception.code, "mount-src-invalid")

    def test_decoy_and_real_differ_only_in_name_and_source(self) -> None:
        real = container.create_argv(container.container_name("real", 1, 2), IMAGE,
                                     "/p/" + OWNER_LIKE, "65534:65534", COMMAND)
        decoy = container.create_argv(container.container_name("decoy", 3, 4), IMAGE,
                                      "/q/decoy-x/" + OWNER_LIKE, "65534:65534", COMMAND)
        self.assertNotEqual(real, decoy)
        self.assertEqual(mask_args(real), mask_args(decoy))

    def test_name_shape_enforced(self) -> None:
        for bad in ("other-name", "gamebloke-golden-sun-Bad-1-2", "gamebloke-golden-sun-x"):
            with self.assertRaises(trace.TraceError):
                container.create_argv(bad, IMAGE, "/a/b", "65534:65534", COMMAND)
        for role in ("", "UP", "x" * 25, "a b"):
            with self.assertRaises(trace.TraceError):
                container.container_name(role, 1, 2)

    def test_command_and_image_validated(self) -> None:
        for bad in ([], "sh -c true", [1]):
            with self.assertRaises(trace.TraceError):
                container.create_argv(NAME, IMAGE, "/a/b", "65534:65534", bad)
        with self.assertRaises(trace.TraceError):
            container.create_argv(NAME, "bad ref", "/a/b", "65534:65534", COMMAND)

    def test_base_image_matches_the_lane_script(self) -> None:
        text = (HERE.parent.parent / "scripts" / "linux-lane.sh").read_text()
        match = re.search(r"GBL_LINUX_IMAGE:-([^}]+)\}", text)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), container.BASE_IMAGE)


class SensitivityArgvTests(Workspace):
    def call(self, src: Path, relax: Any, root: Optional[Path] = None) -> List[str]:
        root = root or (self.tmp / "private-root")
        return container.sensitivity_argv(NAME, IMAGE, str(src), "0:0", COMMAND, str(root), relax)

    def test_all_five_equals_invariant_with_five_weakenings(self) -> None:
        decoy = self.make_decoy()
        weak = self.call(decoy, list(container.RELAX_CHOICES))
        base = container.create_argv(NAME, IMAGE, str(decoy), "0:0", COMMAND)
        self.assertNotIn("--read-only", weak)
        self.assertNotIn("--ipc", weak)
        self.assertNotIn("--cap-drop", weak)
        self.assertEqual(weak[weak.index("--network") + 1], "bridge")
        self.assertFalse(weak[weak.index("--mount") + 1].endswith("readonly"))
        expected = list(base)
        expected.remove("--read-only")
        index = expected.index("--ipc")
        del expected[index:index + 2]
        index = expected.index("--cap-drop")
        del expected[index:index + 2]
        expected[expected.index("--network") + 1] = "bridge"
        expected[expected.index("--mount") + 1] = weak[weak.index("--mount") + 1]
        self.assertEqual(weak, expected)

    def test_each_single_relaxation_weakens_only_itself(self) -> None:
        decoy = self.make_decoy()
        base = container.create_argv(NAME, IMAGE, str(decoy), "0:0", COMMAND)
        for choice in container.RELAX_CHOICES:
            weak = self.call(decoy, [choice])
            self.assertNotEqual(weak, base, choice)
            self.assertEqual(weak.count("--mount"), 1)
            others = [c for c in container.RELAX_CHOICES if c != choice]
            self.assertEqual(("--read-only" in weak), choice != "rootfs")
            self.assertEqual(("--ipc" in weak), choice != "ipc")
            self.assertEqual(("--cap-drop" in weak), choice != "caps")
            self.assertEqual(weak[weak.index("--network") + 1] == "none", choice != "network")
            self.assertEqual(weak[weak.index("--mount") + 1].endswith(",readonly"),
                             choice != "mount")
            self.assertEqual(len(others), 4)

    def test_real_paths_refused(self) -> None:
        root = self.tmp / "private-root"
        decoy = self.make_decoy(root)
        cases = []
        plain = root / "plain"
        plain.mkdir()
        (plain / OWNER_LIKE).write_bytes(b"x")
        cases.append(plain / OWNER_LIKE)
        owner = self.tmp / "private" / "owner-roms"
        owner_decoy = self.make_decoy(owner)
        cases.append(owner_decoy)
        link_dir = root / "decoy-link"
        link_dir.mkdir()
        (link_dir / "l.gba").symlink_to(decoy)
        cases.append(link_dir / "l.gba")
        dir_dir = root / "decoy-dir"
        (dir_dir / "d.gba").mkdir(parents=True)
        cases.append(dir_dir / "d.gba")
        nested = root / "decoy-n" / "deeper"
        nested.mkdir(parents=True)
        (nested / "f.gba").write_bytes(b"x")
        cases.append(nested / "f.gba")
        for case in cases:
            relax = ["rootfs"]
            root_arg = owner if case == owner_decoy else root
            with self.assertRaises(trace.TraceError, msg=str(case.name)) as caught:
                self.call(case, relax, root_arg)
            self.assertEqual(caught.exception.code, "sensitivity-real-path")
        with self.assertRaises(trace.TraceError) as caught:
            container.sensitivity_argv(NAME, IMAGE, "decoy-a/f.gba", "0:0", COMMAND,
                                       str(root), ["rootfs"])
        self.assertEqual(caught.exception.code, "sensitivity-real-path")
        with self.assertRaises(trace.TraceError):
            container.sensitivity_argv(NAME, IMAGE, str(decoy), "0:0", COMMAND, "rel", ["mount"])

    def test_bad_relax_refused(self) -> None:
        decoy = self.make_decoy()
        for bad in ([], ["capss"], ["rootfs", ""], "rootfs", ["Rootfs"], [None]):
            with self.assertRaises(trace.TraceError, msg=repr(bad)) as caught:
                self.call(decoy, bad)
            self.assertEqual(caught.exception.code, "sensitivity-relax-invalid")

    def test_signature_has_no_rom_path_parameter(self) -> None:
        names = container.sensitivity_argv.__code__.co_varnames[
            :container.sensitivity_argv.__code__.co_argcount]
        self.assertEqual(names, ("name", "image_ref", "decoy_src", "user", "command",
                                 "private_root", "relax"))
        for item in names:
            self.assertNotIn("rom", item)
            self.assertNotIn("real", item)

    def test_weakened_container_reports_probes_that_can_succeed(self) -> None:
        decoy = self.make_decoy()
        transport = self.transport()
        client = container.DockerClient(transport=transport)
        argv = self.call(decoy, list(container.RELAX_CHOICES))
        self.assertEqual(client.run(argv)[0], 0)
        status, out = client.run(["start", "-a", NAME])
        lines = out.decode().splitlines()
        for key in container.CONTROL_IDS[1:8]:
            self.assertIn("control %s ok" % key, lines)


def good_inspect(case: Workspace, scenario: str = "ok") -> Dict[str, Any]:
    """Create through the stub with the real argument list and return its inspect pieces."""
    transport = case.transport(scenario)
    client = container.DockerClient(transport=transport)
    src = "/p/decoy-a/" + OWNER_LIKE
    argv = container.create_argv(NAME, IMAGE, src, "65534:65534", COMMAND)
    assert client.run(argv)[0] == 0
    status, out = client.run(["inspect", NAME])
    assert status == 0
    return {"bytes": out, "src": src, "image_id": stub.image_id(IMAGE)}


class InspectTests(Workspace):
    def check(self, doc: Any, info: Dict[str, Any]) -> Optional[str]:
        raw = json.dumps(doc).encode("utf-8")
        return container.check_inspect(raw, NAME, info["image_id"], "65534:65534", info["src"])

    def test_good_inspect_passes(self) -> None:
        info = good_inspect(self)
        self.assertIsNone(container.check_inspect(
            info["bytes"], NAME, info["image_id"], "65534:65534", info["src"]))

    def test_one_fault_mutations(self) -> None:
        info = good_inspect(self)
        base = json.loads(info["bytes"].decode())
        host = lambda d: d[0]["HostConfig"]
        cases = [
            ("inspect-rootfs", lambda d: host(d).update(ReadonlyRootfs=False)),
            ("inspect-network", lambda d: host(d).update(NetworkMode="bridge")),
            ("inspect-ipc", lambda d: host(d).update(IpcMode="host")),
            ("inspect-privileged", lambda d: host(d).update(Privileged=True)),
            ("inspect-caps", lambda d: host(d).update(CapDrop=[])),
            ("inspect-caps", lambda d: host(d).update(CapDrop=None)),
            ("inspect-caps", lambda d: host(d).update(CapAdd=["NET_ADMIN"])),
            ("inspect-secopt", lambda d: host(d).update(SecurityOpt=None)),
            ("inspect-secopt", lambda d: host(d).update(SecurityOpt=["seccomp=unconfined"])),
            ("inspect-secopt", lambda d: host(d).update(
                SecurityOpt=["no-new-privileges", "seccomp=unconfined"])),
            ("inspect-secopt", lambda d: host(d).update(
                SecurityOpt=["no-new-privileges:true", "apparmor=unconfined"])),
            ("inspect-limits", lambda d: host(d).update(PidsLimit=65)),
            ("inspect-limits", lambda d: host(d).update(Memory=1)),
            ("inspect-limits", lambda d: host(d).update(NanoCpus=1)),
            ("inspect-logging", lambda d: host(d).update(LogConfig={"Type": "json-file"})),
            ("inspect-user", lambda d: d[0]["Config"].update(User="0:0")),
            ("inspect-mounts", lambda d: d[0]["Mounts"][0].update(RW=True)),
            ("inspect-mounts", lambda d: d[0]["Mounts"][0].update(Destination="/rom/x.gba")),
            ("inspect-mounts", lambda d: d[0]["Mounts"].append(
                dict(d[0]["Mounts"][0]))),
            ("inspect-mounts", lambda d: d[0]["Mounts"].append(
                {"Type": "volume", "Destination": "/v", "RW": True})),
            ("inspect-mounts", lambda d: host(d).update(Binds=["/a:/b:rw"])),
            ("inspect-mounts", lambda d: d[0]["Mounts"][0].update(Source="/other")),
            ("inspect-tmpfs", lambda d: host(d).update(
                Tmpfs={"/scratch": "rw,nosuid,nodev,size=64m,mode=1777"})),
            ("inspect-tmpfs", lambda d: host(d).update(
                Tmpfs={"/scratch": "rw,noexec,nosuid,nodev,size=128m,mode=1777"})),
            ("inspect-tmpfs", lambda d: host(d)["Tmpfs"].update({"/tmp": "rw"})),
            ("inspect-tmpfs", lambda d: host(d).update(Tmpfs={})),
            ("inspect-labels", lambda d: d[0]["Config"].update(Labels={})),
            ("inspect-labels", lambda d: d[0]["Config"]["Labels"].pop("gamebloke.task")),
            ("inspect-name", lambda d: d[0].update(Name="/other-name")),
            ("inspect-image", lambda d: d[0].update(Image="sha256:" + "0" * 64)),
            ("inspect-count", lambda d: d.append(copy.deepcopy(d[0]))),
            ("inspect-count", lambda d: d.clear()),
        ]
        for code, mutate in cases:
            doc = copy.deepcopy(base)
            mutate(doc)
            self.assertEqual(self.check(doc, info), code, code)

    def test_malformed_and_no_path_in_result(self) -> None:
        info = good_inspect(self)
        self.assertEqual(container.check_inspect(b"not json", NAME, "x", "0:0", "/a"),
                         "inspect-malformed")
        doc = json.loads(info["bytes"].decode())
        doc[0]["Mounts"][0]["Source"] = "/srv/owner/secret.gba"
        code = self.check(doc, info)
        self.assertEqual(code, "inspect-mounts")
        self.assertNotIn("secret", code)
        self.assertNotIn("/", code)

    def test_source_comparison_uses_the_given_source(self) -> None:
        info = good_inspect(self)
        code = container.check_inspect(info["bytes"], NAME, info["image_id"],
                                       "65534:65534", "/different")
        self.assertEqual(code, "inspect-mounts")

    def test_stub_scenarios_flip_the_gate(self) -> None:
        for scenario, code in (("inspect-rw", "inspect-rootfs"), ("bind-rw", "inspect-mounts"),
                               ("net-bridge", "inspect-network")):
            info = good_inspect(self, scenario)
            self.assertEqual(container.check_inspect(
                info["bytes"], NAME, info["image_id"], "65534:65534", info["src"]), code)


class SplitOutputTests(unittest.TestCase):
    def sample(self, trace_lines: bytes = b'{"a":1}\n{"b":2}\n', rc: int = 1) -> bytes:
        return (b'{"status":"GUEST_STOP"}\n\nGBL44-TRACE\n' + trace_lines +
                b"\nGBL44-RC " + str(rc).encode() + b"\n")

    def test_well_formed_splits(self) -> None:
        js, tr, rc = container.split_attempt_output(self.sample())
        self.assertEqual(js, b'{"status":"GUEST_STOP"}')
        self.assertEqual(tr, b'{"a":1}\n{"b":2}\n')
        self.assertEqual(rc, 1)

    def test_empty_trace_part(self) -> None:
        js, tr, rc = container.split_attempt_output(self.sample(b"", 0))
        self.assertEqual((tr, rc), (b"", 0))

    def test_wrapper_shape_without_trailing_newline_in_json(self) -> None:
        raw = b'{"x":1}\nGBL44-TRACE\nGBL44-RC 0\n'
        self.assertEqual(container.split_attempt_output(raw), (b'{"x":1}', b"", 0))

    def test_refusals(self) -> None:
        good = self.sample()
        bad = [
            good.replace(b"GBL44-TRACE", b"GBL44-TRACX"),
            good.replace(b"GBL44-RC 1", b"GBL44-RC x"),
            good.replace(b"GBL44-RC 1", b"GBL44-RC 999"),
            good.replace(b"\nGBL44-RC 1\n", b"\n"),
            good + b"GBL44-TRACE\nGBL44-RC 0\n",
            b'{"a":"GBL44-RC 0"}\n' + good,
            b"",
            good.replace(b'{"a":1}', b'{"a":"GBL44-x"}'),
        ]
        for raw in bad:
            with self.assertRaises(trace.TraceError, msg=raw[:40]) as caught:
                container.split_attempt_output(raw)
            self.assertEqual(caught.exception.code, "output-malformed")

    def test_part_caps(self) -> None:
        big = b"x" * (container.STDOUT_LIMIT + 1)
        with self.assertRaises(trace.TraceError):
            container.split_attempt_output(big + b"\nGBL44-TRACE\nGBL44-RC 0\n")


class WrapperTests(unittest.TestCase):
    def test_three_attempt_shapes(self) -> None:
        for mask, capacity in ((0, 0), (4, 64), (14, 65536)):
            argv = container.attempt_wrapper(mask, capacity, 120, "/rom/in.gba")
            self.assertEqual(argv[:2], ["sh", "-c"])
            tail = argv[4:]
            self.assertEqual(tail[:4], ["/usr/local/bin/gamebloke-run", "--rom", "/rom/in.gba",
                                        "--frames"])
            self.assertEqual(tail[4], "120")
            self.assertEqual("--trace-mask" in tail, mask != 0)
            if mask:
                self.assertEqual(tail[tail.index("--trace-mask") + 1], str(mask))
                self.assertEqual(tail[tail.index("--trace-capacity") + 1], str(capacity))
                self.assertEqual(tail[tail.index("--trace-output") + 1], "/scratch/t.jsonl")

    def test_only_write_target_is_scratch_and_always_exit_zero(self) -> None:
        script = container.attempt_wrapper(4, 64, 120, "/rom/in.gba")[2]
        self.assertNotIn(">", script)
        self.assertTrue(script.rstrip().endswith("exit 0"))
        paths = re.findall(r"/[A-Za-z0-9_./-]+", script)
        for path in paths:
            self.assertTrue(path.startswith("/scratch/"), path)
        self.assertIn("GBL44-TRACE", script)
        self.assertIn("GBL44-RC", script)

    def test_wrapper_rejects_bad_inputs(self) -> None:
        for args in ((-1, 1, 120, "/rom/in.gba"), (4, 0, 120, "/rom/in.gba"),
                     (4, 70000, 120, "/rom/in.gba"), (4, 64, 0, "/rom/in.gba"),
                     (4, 64, 120, "rom/in.gba"), (4, 64, 120, "/scratch/x"),
                     (4, 64, 120, "/rom/a b.gba"), (True, 64, 120, "/rom/in.gba")):
            with self.assertRaises(trace.TraceError, msg=repr(args)):
                container.attempt_wrapper(*args)


class DockerClientTests(Workspace):
    def script(self, body: str) -> str:
        path = self.tmp / ("docker-%d" % len(list(self.tmp.glob("docker-*"))))
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)
        return str(path)

    def test_calls_go_through_the_transport_as_argument_lists(self) -> None:
        transport = self.transport()
        client = container.DockerClient(transport=transport)
        self.assertEqual(client.run(["docker", "version"])[0], 0)
        self.assertEqual(client.run(["image", "inspect", IMAGE])[0], 0)
        log = stub.read_log(transport.state_dir)
        self.assertEqual([entry["args"] for entry in log],
                         [["version"], ["image", "inspect", IMAGE]])

    def test_allow_list_blocks_broad_commands_before_running(self) -> None:
        transport = self.transport()
        client = container.DockerClient(transport=transport)
        for args in (["prune"], ["system", "prune", "-f"], ["container", "prune"], ["run", "x"],
                     ["exec", "x", "sh"], ["cp", "a", "b"], ["image", "prune"], ["image"],
                     ["--host", "x", "ps"], [], ["docker"], ["network", "rm", "x"]):
            with self.assertRaises(trace.TraceError, msg=repr(args)) as caught:
                client.run(args)
            self.assertEqual(caught.exception.code, "docker-subcommand-refused")
        self.assertEqual(stub.read_log(transport.state_dir), [])

    def test_allowed_subcommands_pass_the_gate(self) -> None:
        for args in (["version"], ["image", "inspect", "x"], ["pull", "x"], ["build", "."],
                     ["create", "x"], ["inspect", "x"], ["start", "-a", "x"], ["rm", "-f", "x"],
                     ["rmi", "x"], ["ps", "-a"], ["images"], ["kill", "x"]):
            container.DockerClient.check_allowed(args)

    def test_unavailable_docker(self) -> None:
        client = container.DockerClient(self.script("exit 1"))
        self.assertFalse(client.available())
        with self.assertRaises(trace.TraceError) as caught:
            client.require_available()
        self.assertEqual(caught.exception.code, "docker-unavailable")
        missing = container.DockerClient(str(self.tmp / "no-such-docker"))
        self.assertFalse(missing.available())
        down = container.DockerClient(transport=self.transport("docker-down"))
        self.assertFalse(down.available())
        self.assertTrue(container.DockerClient(transport=self.transport()).available())

    def test_timeout_kills_the_process_group(self) -> None:
        marker = self.tmp / "alive"
        client = container.DockerClient(self.script(
            "(sleep 3; echo x > '%s') &\nsleep 5" % marker))
        with self.assertRaises(trace.TraceError) as caught:
            client.run(["version"], timeout=0.5)
        self.assertEqual(caught.exception.code, "docker-timeout")

    def test_real_executable_output_is_capped(self) -> None:
        client = container.DockerClient(self.script("head -c 200000 /dev/zero"),
                                        output_limit=1000)
        with self.assertRaises(trace.TraceError) as caught:
            client.run(["version"], timeout=10)
        self.assertEqual(caught.exception.code, "docker-output-too-large")

    def test_transport_oversize_is_capped(self) -> None:
        class Big:
            def call(self, args: Any, timeout: float, stdin_bytes: Any) -> Any:
                return 0, b"x" * 100
        client = container.DockerClient(transport=Big(), output_limit=10)
        with self.assertRaises(trace.TraceError) as caught:
            client.run(["version"])
        self.assertEqual(caught.exception.code, "docker-output-too-large")

    def test_stdin_path_uses_arguments_and_timeout(self) -> None:
        client = container.DockerClient(self.script("cat"))
        self.assertEqual(client.run(["build", "-"], 10, b"hello"), (0, b"hello"))
        slow = container.DockerClient(self.script("sleep 5"))
        with self.assertRaises(trace.TraceError) as caught:
            slow.run(["build", "-"], 0.5, b"x")
        self.assertEqual(caught.exception.code, "docker-timeout")


class StubBehaviorTests(Workspace):
    def client(self, scenario: str = "ok", foreign: str = "",
               extra: Optional[Dict[str, str]] = None) -> container.DockerClient:
        return container.DockerClient(transport=self.transport(scenario, foreign, extra))

    def test_version_and_image_inspect(self) -> None:
        client = self.client()
        self.assertEqual(client.run(["version"]), (0, b"29.5.2\n"))
        status, out = client.run(["image", "inspect", IMAGE])
        doc = json.loads(out.decode())
        self.assertEqual((status, doc[0]["Id"], doc[0]["RepoDigests"]),
                         (0, stub.image_id(IMAGE), [IMAGE]))

    def test_base_missing_pull_and_build_scenarios(self) -> None:
        client = self.client("base-missing")
        self.assertEqual(client.run(["image", "inspect", IMAGE])[0], 1)
        self.assertEqual(client.run(["pull", IMAGE])[0], 0)
        self.assertEqual(client.run(["image", "inspect", IMAGE])[0], 0)
        self.assertEqual(self.client("pull-fail").run(["pull", IMAGE])[0], 1)
        self.assertEqual(self.client("build-fail").run(["build", "-t", TASK_IMAGE, "."])[0], 1)

    def test_create_records_and_start_derives_controls(self) -> None:
        client = self.client()
        argv = container.create_argv(NAME, IMAGE, "/p/decoy-a/" + OWNER_LIKE, "65534:65534",
                                     COMMAND)
        status, out = client.run(argv)
        self.assertEqual((status, out.decode().strip()), (0, stub.container_id(NAME)))
        self.assertEqual(client.run(argv)[0], 1)
        status, out = client.run(["start", "-a", NAME])
        lines = out.decode().splitlines()
        for key in container.CONTROL_IDS[1:8]:
            self.assertIn("control %s denied" % key, lines)
        self.assertIn("control scratch-writable ok", lines)
        self.assertIn("control decoy-readable ok", lines)
        self.assertTrue(any(l.startswith("identity binary_sha256 ") for l in lines))
        self.assertIn("identity toolchain cmake=3.0;gcc=13;arch=aarch64", lines)
        self.assertEqual(len([l for l in lines if l.startswith("control ")]), 9)

    def test_controls_flip_with_recorded_arguments(self) -> None:
        decoy = self.make_decoy()
        root = str(self.tmp / "private-root")
        for relax, flipped in (("rootfs", ["sibling-sav-denied", "sibling-srm-denied",
                                           "rootfs-write-denied", "tmp-write-denied"]),
                               ("mount", ["mount-write-denied"]),
                               ("network", ["network-denied"]), ("ipc", ["shm-absent"]),
                               ("caps", [])):
            client = self.client()
            argv = container.sensitivity_argv(NAME, IMAGE, str(decoy), "0:0", COMMAND, root,
                                              [relax])
            client.run(argv)
            lines = client.run(["start", "-a", NAME])[1].decode().splitlines()
            for key in container.CONTROL_IDS[1:8]:
                want = "ok" if key in flipped else "denied"
                self.assertIn("control %s %s" % (key, want), lines, (relax, key))

    def test_deviation_scenarios(self) -> None:
        for scenario, key, value in (("mount-write-ok", "mount-write-denied", "ok"),
                                     ("network-open", "network-denied", "ok"),
                                     ("unreadable", "decoy-readable", "denied"),
                                     ("shm-present", "shm-absent", "ok")):
            client = self.client(scenario)
            client.run(container.create_argv(NAME, IMAGE, "/p/decoy-a/f.gba", "0:0", COMMAND))
            lines = client.run(["start", "-a", NAME])[1].decode().splitlines()
            self.assertIn("control %s %s" % (key, value), lines)
        client = self.client("sensitivity-vacuous")
        decoy = self.make_decoy()
        client.run(container.sensitivity_argv(NAME, IMAGE, str(decoy), "0:0", COMMAND,
                                              str(self.tmp / "private-root"),
                                              list(container.RELAX_CHOICES)))
        lines = client.run(["start", "-a", NAME])[1].decode().splitlines()
        for key in container.CONTROL_IDS[1:8]:
            self.assertIn("control %s denied" % key, lines)

    def test_rom_touch_changes_modification_time(self) -> None:
        decoy = self.make_decoy()
        before = os.stat(decoy).st_mtime
        client = self.client("rom-touch")
        client.run(container.create_argv(NAME, IMAGE, str(decoy), "0:0", COMMAND))
        client.run(["start", "-a", NAME])
        self.assertGreater(os.stat(decoy).st_mtime, before)

    def test_role_output_environment(self) -> None:
        canned = self.tmp / "out.bin"
        canned.write_bytes(b"canned output\n")
        name = container.container_name("bus-dma", 1, 2)
        client = self.client(extra={"GBL_STUB_OUT_ROLE_BUS_DMA": str(canned)})
        client.run(container.create_argv(name, IMAGE, "/p/f.gba", "0:0", COMMAND))
        self.assertEqual(client.run(["start", "-a", name]), (0, b"canned output\n"))

    def test_unknown_and_broad_commands_return_97_and_log(self) -> None:
        transport = self.transport()
        for args in (["prune"], ["system", "prune"], ["run", "x"], ["exec", "x"]):
            self.assertEqual(stub.handle(args, transport.state_dir, "ok", {})[0], 97)
        self.assertEqual(len(stub.read_log(transport.state_dir)), 4)

    def test_stub_requires_state_variable(self) -> None:
        saved = os.environ.pop("GBL_STUB_STATE", None)
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(stub.main(["version"]), 98)
        finally:
            if saved is not None:
                os.environ["GBL_STUB_STATE"] = saved


class StubSmokeTests(Workspace):
    def run_wrapper(self, state: Path, *args: str) -> Any:
        env = dict(os.environ)
        env["GBL_STUB_STATE"] = str(state)
        env.pop("GBL_STUB_SCENARIO", None)
        return subprocess.run([str(WRAPPER)] + list(args), env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60)

    def test_smoke_create_inspect_rm_matches_in_process(self) -> None:
        shell_state = self.tmp / "shell"
        shell_state.mkdir()
        proc_state = self.tmp / "proc"
        proc_state.mkdir()
        argv = container.create_argv(NAME, IMAGE, "/p/decoy-a/" + OWNER_LIKE, "0:0", COMMAND)[1:]
        for args in (["version"], argv, ["inspect", NAME], ["rm", "-f", NAME]):
            real = self.run_wrapper(shell_state, *args)
            status, out = stub.handle(args, proc_state, "ok", {})
            self.assertEqual((real.returncode, real.stdout), (status, out), args[0])
        self.assertTrue(os.access(str(WRAPPER), os.X_OK))

    def test_smoke_prune_is_refused_and_logged(self) -> None:
        state = self.tmp / "s"
        state.mkdir()
        done = self.run_wrapper(state, "system", "prune", "-f")
        self.assertEqual(done.returncode, 97)
        self.assertEqual(stub.read_log(state)[0]["args"], ["system", "prune", "-f"])

    def test_wrapper_script_runs_with_a_fake_runner(self) -> None:
        # The script text is executed by a plain shell with a stand-in runner, no Docker.
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "runner"
            fake.write_text('#!/bin/sh\necho \'{"status":"GUEST_STOP"}\'\nexit 1\n')
            fake.chmod(0o755)
            argv = container.attempt_wrapper(0, 0, 120, "/rom/in.gba")
            argv[4] = str(fake)
            done = subprocess.run(argv, stdout=subprocess.PIPE, timeout=30)
        self.assertEqual(done.returncode, 0)
        js, tr, rc = container.split_attempt_output(done.stdout)
        self.assertEqual((js, tr, rc), (b'{"status":"GUEST_STOP"}', b"", 1))


class CleanupTests(Workspace):
    def build_image(self, client: container.DockerClient, ref: str = TASK_IMAGE,
                    labelled: bool = True) -> None:
        args = ["build", "-t", ref]
        if labelled:
            args += ["--label", container.TASK_LABEL]
        self.assertEqual(client.run(args + ["-f", "Dockerfile", "ctx"])[0], 0)

    def make_containers(self, client: container.DockerClient, count: int = 3) -> List[str]:
        names = []
        for number in range(count):
            name = container.container_name("attempt-%d" % number, 10 + number, 99)
            names.append(name)
            self.assertEqual(client.run(container.create_argv(
                name, TASK_IMAGE, "/p/decoy-a/f.gba", "65534:65534", COMMAND))[0], 0)
        return names

    def test_removes_only_task_resources_and_leaves_foreign(self) -> None:
        transport = self.transport(foreign="other-app,zzz-gamebloke-golden-sun-x")
        client = container.DockerClient(transport=transport)
        self.build_image(client)
        names = self.make_containers(client)
        receipt = container.cleanup_resources(client, names, TASK_IMAGE)
        self.assertEqual(receipt["containers_removed"], 3)
        self.assertTrue(receipt["image_removed"])
        self.assertEqual(receipt["failed"], [])
        self.assertEqual(receipt["leftovers"], [])
        self.assertTrue(receipt["clean"])
        self.assertEqual(sorted(receipt), ["clean", "containers_removed", "failed",
                                           "image_removed", "leftovers"])
        state = json.loads((transport.state_dir / "state.json").read_text())
        self.assertEqual(state["foreign"], ["other-app", "zzz-gamebloke-golden-sun-x"])
        self.assertEqual(state["containers"], {})
        self.assertEqual(state["images"], {})
        for entry in stub.read_log(transport.state_dir):
            args = entry["args"]
            self.assertNotIn(args[0], ("system",))
            self.assertFalse(any("prune" in part for part in args))
            if args[0] == "rm":
                self.assertTrue(args[-1].startswith(container.NAME_PREFIX), args)

    def test_foreign_name_refused_and_not_removed(self) -> None:
        transport = self.transport(foreign="other-app,zzz-gamebloke-golden-sun-x")
        client = container.DockerClient(transport=transport)
        self.build_image(client)
        names = self.make_containers(client, 1)
        for foreign in ("other-app", "zzz-gamebloke-golden-sun-x"):
            with self.assertRaises(trace.TraceError) as caught:
                container.cleanup_resources(client, names + [foreign], None)
            self.assertEqual(caught.exception.code, "cleanup-foreign-name")
        state = json.loads((transport.state_dir / "state.json").read_text())
        self.assertEqual(len(state["foreign"]), 2)
        self.assertEqual(len(state["containers"]), 1)
        self.assertFalse(any(e["args"][0] == "rm" for e in stub.read_log(transport.state_dir)))

    def test_a_prefixed_container_without_the_task_label_or_shape_is_refused(self) -> None:
        shaped = "gamebloke-golden-sun-controls-1-2"
        unshaped = container.NAME_PREFIX + "bad"
        transport = self.transport(foreign=shaped + "," + unshaped)
        client = container.DockerClient(transport=transport)
        for foreign in (shaped, unshaped):
            with self.assertRaises(trace.TraceError) as caught:
                container.cleanup_resources(client, [foreign], None)
            self.assertEqual(caught.exception.code, "cleanup-foreign-name", foreign)
        self.assertFalse(any(e["args"][0] == "rm" for e in stub.read_log(transport.state_dir)))

    def test_foreign_image_refused(self) -> None:
        client = container.DockerClient(transport=self.transport())
        self.build_image(client, "other-repo:t", True)
        self.build_image(client, container.IMAGE_REPO + ":nolabel", False)
        with self.assertRaises(trace.TraceError) as caught:
            container.cleanup_resources(client, [], "other-repo:t")
        self.assertEqual(caught.exception.code, "cleanup-foreign-image")
        with self.assertRaises(trace.TraceError) as caught:
            container.cleanup_resources(client, [], container.IMAGE_REPO + ":nolabel")
        self.assertEqual(caught.exception.code, "cleanup-foreign-image")

    def test_base_image_is_protected(self) -> None:
        transport = self.transport()
        client = container.DockerClient(transport=transport)
        for ref in (container.BASE_IMAGE, "ubuntu:24.04"):
            with self.assertRaises(trace.TraceError) as caught:
                container.cleanup_resources(client, [], ref)
            self.assertEqual(caught.exception.code, "cleanup-base-image-protected")
        self.assertFalse(any(e["args"][0] in ("rmi", "rm")
                             for e in stub.read_log(transport.state_dir)))

    def test_list_leftovers(self) -> None:
        client = container.DockerClient(transport=self.transport(foreign="zzz-gamebloke-golden-sun-x"))
        self.assertEqual(container.list_leftovers(client), [])
        self.build_image(client)
        names = self.make_containers(client, 2)
        self.assertEqual(container.list_leftovers(client), sorted(names) + [TASK_IMAGE])

    def test_removal_failure_is_reported_not_raised(self) -> None:
        class FailRm(stub.InProcessTransport):
            def call(self, args: Any, timeout: float, stdin_bytes: Any) -> Any:
                if args[0] == "rm":
                    stub.handle(args, self.state_dir, self.scenario, self.env)
                    return 1, b""
                return super().call(args, timeout, stdin_bytes)
        base = self.transport()
        transport = FailRm(base.state_dir, "ok", base.env)
        client = container.DockerClient(transport=transport)
        self.build_image(client)
        names = self.make_containers(client, 1)
        receipt = container.cleanup_resources(client, names, TASK_IMAGE)
        self.assertFalse(receipt["clean"])
        self.assertTrue(receipt["failed"])
        self.assertEqual(receipt["containers_removed"], 0)

    def test_every_tag_of_the_repository_is_removed(self) -> None:
        transport = self.transport(foreign="other-app")
        client = container.DockerClient(transport=transport)
        tags = [container.IMAGE_REPO + suffix for suffix in (":t1", ":t1-driver", ":t2")]
        for tag in tags:
            self.build_image(client, tag)
        self.build_image(client, "other-repo:keep", True)
        names: List[str] = []
        receipt = container.cleanup_resources(client, names, tags)
        self.assertTrue(receipt["clean"])
        self.assertTrue(receipt["image_removed"])
        self.assertEqual(receipt["leftovers"], [])
        state = json.loads((transport.state_dir / "state.json").read_text())
        self.assertEqual(sorted(state["images"]), ["other-repo:keep"])

    def test_one_failing_tag_removal_is_reported(self) -> None:
        class FailRmi(stub.InProcessTransport):
            def call(self, args: Any, timeout: float, stdin_bytes: Any) -> Any:
                if args[0] == "rmi" and args[-1].endswith(":t2"):
                    return 1, b""
                return super().call(args, timeout, stdin_bytes)
        base = self.transport()
        client = container.DockerClient(transport=FailRmi(base.state_dir, "ok", base.env))
        tags = [container.IMAGE_REPO + ":t1", container.IMAGE_REPO + ":t2"]
        for tag in tags:
            self.build_image(client, tag)
        receipt = container.cleanup_resources(client, [], tags)
        self.assertFalse(receipt["clean"])
        self.assertEqual(receipt["failed"], ["image-rmi-failed"])
        self.assertEqual(receipt["leftovers"], [container.IMAGE_REPO + ":t2"])

    def test_missing_container_is_not_an_error(self) -> None:
        client = container.DockerClient(transport=self.transport())
        receipt = container.cleanup_resources(
            client, [container.container_name("gone", 1, 2)], None)
        self.assertTrue(receipt["clean"])
        self.assertEqual(receipt["containers_removed"], 0)

    def test_cleanup_command_writes_receipt_with_fake_docker(self) -> None:
        root = self.tmp / "private"
        root.mkdir()
        args = container.argparse.Namespace(
            docker="docker", private_root=str(root / "phase"), receipt_name="cleanup.json",
            image=None)
        original = container.DockerClient
        transport = self.transport()

        class Faked(original):
            def __init__(self, docker: str = "docker", **kw: Any) -> None:
                super().__init__(docker, transport=transport)
        container.DockerClient = Faked
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(container.command_cleanup(args), 0)
        finally:
            container.DockerClient = original
        receipt = root / "phase" / "cleanup.json"
        self.assertEqual(stat.S_IMODE(os.stat(receipt).st_mode), 0o600)
        self.assertTrue(json.loads(receipt.read_text())["clean"])
        container.DockerClient = Faked
        try:
            with self.assertRaises(trace.TraceError) as caught:
                container.command_cleanup(args)
        finally:
            container.DockerClient = original
        self.assertEqual(caught.exception.code, "cleanup-receipt-failed")


class FinalizeTests(Workspace):
    CLEAN = {"clean": True, "containers_removed": 2, "failed": [], "image_removed": True,
             "leftovers": []}
    NOTHING = {"clean": True, "containers_removed": 0, "failed": [], "image_removed": False,
               "leftovers": []}

    def pending(self, kind: str) -> Dict[str, Any]:
        obs = trace.synthetic_observation(kind)
        obs["cleanup"] = "pending"
        return obs

    def refused(self, obs: Any, receipt: Any) -> str:
        with self.assertRaises(trace.TraceError) as caught:
            container.finalize_observation(obs, receipt)
        return caught.exception.code

    def test_clean_receipt_gives_image_removed_and_renders(self) -> None:
        for kind in ("executed-arm", "blocked-control-failed", "blocked-parity-failed",
                     "blocked-rom-missing", "executed-thumb"):
            done = container.finalize_observation(self.pending(kind), dict(self.CLEAN))
            self.assertEqual(done["cleanup"], "image-removed", kind)
            trace.validate_record(trace.render_record(done))

    def test_nothing_created_for_unbuilt_blocked_kinds(self) -> None:
        for kind in ("blocked-docker-unavailable", "blocked-base-image-unavailable",
                     "blocked-image-build-failed"):
            for receipt in (None, dict(self.NOTHING)):
                done = container.finalize_observation(self.pending(kind), receipt)
                self.assertEqual(done["cleanup"], "nothing-created", kind)
                trace.validate_record(trace.render_record(done))

    def test_pending_is_not_rendered(self) -> None:
        with self.assertRaises(trace.TraceError) as caught:
            trace.render_record(self.pending("executed-arm"))
        self.assertEqual(caught.exception.code, "observation-cleanup-pending")

    def test_incomplete_receipts_are_refused(self) -> None:
        for change in ({"leftovers": ["gamebloke-golden-sun-x"]},
                       {"failed": ["image-rmi-failed"]}, {"clean": False},
                       {"image_removed": False}):
            receipt = dict(self.CLEAN)
            receipt.update(change)
            self.assertEqual(self.refused(self.pending("executed-arm"), receipt),
                             "cleanup-incomplete", change)
        self.assertEqual(self.refused(self.pending("executed-arm"), None), "cleanup-incomplete")
        self.assertEqual(self.refused(self.pending("executed-arm"), []), "cleanup-incomplete")

    def test_mismatching_states_are_refused(self) -> None:
        self.assertEqual(self.refused(self.pending("blocked-docker-unavailable"),
                                      dict(self.CLEAN)), "cleanup-mismatch")
        final = trace.synthetic_observation("executed-arm")
        self.assertEqual(self.refused(final, dict(self.CLEAN)), "cleanup-mismatch")

    def run_command(self, obs: Dict[str, Any], receipt: Any, nothing: bool) -> Path:
        obs_path = self.tmp / "obs.json"
        obs_path.write_text(json.dumps(obs))
        rec_path = None
        if receipt is not None:
            rec_path = self.tmp / "cleanup.json"
            rec_path.write_text(json.dumps(receipt))
        out = self.tmp / "final.json"
        args = container.argparse.Namespace(
            observation=str(obs_path), cleanup_receipt=str(rec_path) if rec_path else None,
            nothing_created=nothing, out=str(out))
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(container.command_finalize_observation(args), 0)
        self.assertEqual(printed.getvalue().strip(), "finalize-observation ok")
        return out

    def test_command_writes_mode_0600_and_never_overwrites(self) -> None:
        out = self.run_command(self.pending("executed-arm"), dict(self.CLEAN), False)
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o600)
        self.assertEqual(json.loads(out.read_text())["cleanup"], "image-removed")
        with self.assertRaises(trace.TraceError) as caught:
            self.run_command(self.pending("executed-arm"), dict(self.CLEAN), False)
        self.assertEqual(caught.exception.code, "observation-exists")

    def test_command_nothing_created(self) -> None:
        out = self.run_command(self.pending("blocked-docker-unavailable"), None, True)
        self.assertEqual(json.loads(out.read_text())["cleanup"], "nothing-created")

    def test_command_refuses_nothing_created_with_an_image_id(self) -> None:
        with self.assertRaises(trace.TraceError) as caught:
            self.run_command(self.pending("executed-arm"), None, True)
        self.assertEqual(caught.exception.code, "cleanup-incomplete")
        self.assertFalse((self.tmp / "final.json").exists())

    def test_command_requires_exactly_one_source(self) -> None:
        with self.assertRaises(trace.TraceError) as caught:
            self.run_command(self.pending("executed-arm"), dict(self.CLEAN), True)
        self.assertEqual(caught.exception.code, "cleanup-incomplete")

    def test_subcommand_is_registered(self) -> None:
        parsed = trace.build_parser().parse_args(
            ["finalize-observation", "--observation", "a", "--nothing-created", "--out", "b"])
        self.assertIs(parsed.handler, container.command_finalize_observation)


class HookTests(Workspace):
    def test_cleanup_is_registered_and_private_dependent(self) -> None:
        parser = trace.build_parser()
        self.assertIn("cleanup", trace.PRIVATE_DEPENDENT_COMMANDS)
        self.assertNotIn("cleanup", trace.PRIVATE_FREE_COMMANDS)
        self.assertIsNotNone(parser.parse_args(["cleanup", "--receipt-name", "r.json"]))
        self.assertTrue(trace.PRIVATE_DEPENDENT_COMMANDS.isdisjoint(trace.PRIVATE_FREE_COMMANDS))

    def test_other_commands_still_work(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(trace.main(["write-control-roms", "--out", str(self.tmp)]), 0)
        self.assertEqual(len(out.getvalue().split()), 2)
        self.assertIsInstance(trace.synthetic_observation(trace.SYNTHETIC_KINDS[0]), dict)

    def test_cleanup_refuses_in_a_fresh_clone_before_docker(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trace.main(["cleanup", "--private-root", str(self.tmp / "no" / "root"),
                               "--docker", str(self.tmp / "must-not-run")])
        self.assertEqual(code, 2)
        self.assertIn("private-evidence-missing", err.getvalue())

    def test_error_type_is_the_trace_module_type(self) -> None:
        self.assertIs(container.TraceError, trace.TraceError)
        self.assertEqual(trace.TraceError.exit_code, 2)
        source = Path(container.__file__).read_text()
        self.assertNotIn("class " + "TraceError", source)

    def test_receipt_name_is_a_plain_file_name(self) -> None:
        root = self.tmp / "p"
        root.mkdir()
        for bad in ("../x", "a/b", "", ".hidden"):
            args = container.argparse.Namespace(docker="docker", private_root=str(root / "r"),
                                                receipt_name=bad, image=None)
            with self.assertRaises(trace.TraceError) as caught:
                container.command_cleanup(args)
            self.assertEqual(caught.exception.code, "cleanup-receipt-invalid")


REPO_ROOT = HERE.parent.parent
DOCKERFILE = REPO_ROOT / "scripts" / "golden-sun" / "Dockerfile"
CONTROLS_SH = REPO_ROOT / "scripts" / "golden-sun" / "controls.sh"
LANE_SCRIPT = REPO_ROOT / "scripts" / "linux-lane.sh"
PINNED = ("ubuntu:26.04@sha256:"
          "6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c")
COMMIT_A = "a" * 40
ARM_LINE = (
    '{"sequence":"0","guest_cycle":"15","category":4,"instruction_address":"0x08000000",'
    '"opcode":"0xef0b0000","address":"0x00000000","value":"0x00000000","width":0,'
    '"access_class":0,"bus_outcome":0,"exception_kind":3}')
THUMB_LINE = (
    '{"sequence":"0","guest_cycle":"29","category":4,"instruction_address":"0x08000008",'
    '"opcode":"0x0000df0b","address":"0x00000000","value":"0x00000000","width":0,'
    '"access_class":0,"bus_outcome":0,"exception_kind":3}')
ROM_SHA = {"arm": "0c1fd1f1ea4d8cc99524a4ec2c318144eb3aeb9c841af22bb942a146341eb724",
           "thumb": "91f0c83f750d5ba74fca373097247b8d1148f8c200a8b7bb72fa44433bf85ba0"}
GOOD_CYCLES = {"arm": "15", "thumb": "29"}


def run_doc(isa: str, cycles: Optional[str] = None, instructions: str = "1",
            reason: str = "no-bios-swi", sha: Optional[str] = None,
            count: int = 1) -> bytes:
    doc = {
        "status": "GUEST_STOP", "reason": reason, "termination": "no-bios-swi",
        "refusal": None, "fixture": {"id": None, "ran": True, "rom_sha256": ROM_SHA[isa]},
        "claim": {"machine": "agb", "boot": "direct-start", "bios_provider": "none",
                  "cart": {"kind": "rom-only", "rom_sha256": sha or ROM_SHA[isa]}},
        "time": {"cycles": cycles or GOOD_CYCLES[isa], "instructions": instructions},
        "phase10": {"profile_version": 16,
                    "frame": {"state": "incomplete", "reason": "incomplete"}},
        "trace": {"mask": "14", "count": str(count), "capacity": "64", "complete": True,
                  "emitted": True}}
    return json.dumps(doc).encode("utf-8")


def trace_bytes(isa: str, extra: int = 0, opcode: Optional[str] = None) -> bytes:
    line = ARM_LINE if isa == "arm" else THUMB_LINE
    if opcode is not None:
        line = line.replace("0xef0b0000" if isa == "arm" else "0x0000df0b", opcode)
    items = [line]
    for index in range(extra):
        items.append(json.dumps({
            "sequence": str(index + 1), "guest_cycle": "30", "category": 2,
            "instruction_address": "0x08000000", "opcode": "0x00000000",
            "address": "0x03000000", "value": "0x00000000", "width": 4, "access_class": 0,
            "bus_outcome": 0, "exception_kind": 0}))
    return ("\n".join(items) + "\n").encode("utf-8")


def wrapper_output(isa: str) -> bytes:
    return (run_doc(isa) + b"\nGBL44-TRACE\n" + trace_bytes(isa) + b"\nGBL44-RC 1\n")


class FakeHost:
    """Callable host runner: answers like the container unless one field is faulted."""

    def __init__(self, fault: Optional[str] = None, isa: str = "arm") -> None:
        self.fault = fault
        self.isa = isa
        self.calls: List[List[str]] = []

    def __call__(self, argv: List[str]) -> Any:
        self.calls.append(list(argv))
        rom = argv[argv.index("--rom") + 1]
        isa = "thumb" if "thumb" in os.path.basename(rom) else "arm"
        fault = self.fault if isa == self.isa else None
        kwargs: Dict[str, Any] = {}
        extra, opcode = 0, None
        if fault == "cycles":
            kwargs["cycles"] = "16"
        elif fault == "instructions":
            kwargs["instructions"] = "2"
        elif fault == "reason":
            kwargs["reason"] = "other-reason"
        elif fault == "rom":
            kwargs["sha"] = "f" * 64
        elif fault == "opcode":
            opcode = "0xef0c0000" if isa == "arm" else "0x0000df0c"
        elif fault == "trace-count":
            extra = 1
            kwargs["count"] = 2
        with open(argv[argv.index("--trace-output") + 1], "wb") as stream:
            stream.write(trace_bytes(isa, extra, opcode))
        return 1, run_doc(isa, **kwargs)


class GateBase(Workspace):
    """Common setup: a built stub image, a private root, role outputs for the parity runs."""

    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "private-root"
        self.root.mkdir()
        self.ref = container.IMAGE_REPO + ":" + COMMIT_A[:12]
        self.receipt = {
            "schema": container.BUILD_SCHEMA, "outcome": "ok", "blocked_reason": "none",
            "build_commit": COMMIT_A, "base_image_digest": container.BASE_DIGEST,
            "task_image_ref": self.ref, "task_image_id": stub.image_id(self.ref)}
        self.outputs = self.tmp / "outputs"
        self.outputs.mkdir()
        self.roles: Dict[str, str] = {}
        for suffix in ("", "_ROOT"):
            for role, isa in (("PARITY_ARM", "arm"), ("PARITY_THUMB", "thumb")):
                path = self.outputs / (role + suffix + ".out")
                path.write_bytes(wrapper_output(isa))
                self.roles["GBL_STUB_OUT_ROLE_" + role + suffix] = str(path)

    def gate(self, scenario: str = "ok", host: Any = None, mode: int = 0o644,
             extra: Optional[Dict[str, str]] = None, canned: bool = True) -> Any:
        env = dict(self.roles) if canned else {}
        env.update(extra or {})
        self.transport_used = self.transport(scenario, extra=env)
        client = container.DockerClient("docker", transport=self.transport_used)
        if scenario not in ("docker-down",):
            self.assertEqual(client.run(["build", "-f", "Dockerfile", "--label",
                                         container.TASK_LABEL, "-t", self.ref, "ctx"])[0], 0)
        return container.run_controls(client, self.receipt, self.root, host or FakeHost(), mode)

    def log(self) -> List[Dict[str, Any]]:
        return stub.read_log(self.transport_used.state_dir)

    def creates(self) -> List[List[str]]:
        return [entry["args"] for entry in self.log() if entry["args"][0] == "create"]

    @staticmethod
    def role_of(args: List[str]) -> str:
        name = args[args.index("--name") + 1]
        return re.match(r"^gamebloke-golden-sun-(.+)-[0-9]+-[0-9]+$", name).group(1)

    def rows(self, receipt: Dict[str, Any]) -> List[List[str]]:
        return [[row["id"], row["result"]] for row in receipt["rows"]]


class DockerfileTests(unittest.TestCase):
    TEXT = DOCKERFILE.read_text()

    def stages(self) -> List[List[str]]:
        lines = [line for line in self.TEXT.splitlines() if not line.lstrip().startswith("#")]
        starts = [i for i, line in enumerate(lines) if line.startswith("FROM ")]
        self.assertEqual(len(starts), 2)
        return [lines[starts[0]:starts[1]], lines[starts[1]:]]

    def test_two_from_lines_with_the_pinned_base(self) -> None:
        froms = [l for l in self.TEXT.splitlines() if l.startswith("FROM ")]
        self.assertEqual(froms, ["FROM " + PINNED + " AS build", "FROM " + PINNED])

    def test_pin_equals_the_lane_script_and_the_module_constant(self) -> None:
        lane = re.search(r"GBL_LINUX_IMAGE:-([^}]+)\}", LANE_SCRIPT.read_text()).group(1)
        self.assertEqual(lane, PINNED)
        self.assertEqual(container.BASE_IMAGE, PINNED)

    def test_build_stage_installs_and_builds_only_the_runner(self) -> None:
        build = "\n".join(self.stages()[0])
        for package in ("gcc", "cmake", "ninja-build", "make", "python3", "git",
                        "ca-certificates", "curl", "libc6-dev"):
            self.assertRegex(build, r"\b%s\b" % re.escape(package))
        self.assertIn("apt-get install", build)
        self.assertIn("cmake --preset ci", build)
        self.assertIn("--target gamebloke-run", build)
        self.assertEqual(build.count("--target"), 1)
        self.assertIn("python3 -B tests/gates/phase44_trace.py write-control-roms", build)

    def test_runtime_stage_has_no_installer_or_network_tool(self) -> None:
        runtime = "\n".join(self.stages()[1])
        for word in ("apt", "curl", "wget", "pip", "npm", "git ", "http"):
            self.assertNotIn(word, runtime)

    def test_runtime_stage_copies_only_the_listed_files(self) -> None:
        copies = [l.split() for l in self.stages()[1] if l.startswith("COPY ")]
        self.assertEqual(len(copies), 3)
        self.assertEqual(copies[0][1:], [
            "--from=build", "/out/gamebloke-run", "/usr/local/bin/gamebloke-run"])
        self.assertEqual(sorted(copies[1][2:-1]), sorted([
            "/out/arm-swi.gba", "/out/thumb-swi.gba", "/out/toolchain.txt",
            "/out/binary.sha256"]))
        self.assertEqual(copies[1][-1], "/usr/local/share/gbl44/")
        self.assertEqual(copies[2][1:], ["scripts/golden-sun/controls.sh",
                                         "/usr/local/lib/gbl44/controls.sh"])

    def test_no_add_no_private_no_game_bytes(self) -> None:
        for line in self.TEXT.splitlines():
            self.assertFalse(line.startswith("ADD "))
        lowered = self.TEXT.lower()
        for word in ("private", "owner-roms", "golden sun", "bios.bin"):
            self.assertNotIn(word, lowered)
        self.assertNotRegex(self.TEXT, r"COPY [^\n]*\*\.gba")

    def test_labels_and_no_user_or_entrypoint(self) -> None:
        self.assertIn("LABEL gamebloke.project=gamebloke", self.TEXT)
        self.assertIn("LABEL gamebloke.task=golden-sun-trace", self.TEXT)
        for line in self.TEXT.splitlines():
            self.assertFalse(line.startswith("USER "))
            self.assertFalse(line.startswith("ENTRYPOINT"))

    def test_mount_point_and_scratch_exist_in_the_final_stage(self) -> None:
        runtime = "\n".join(self.stages()[1])
        self.assertIn("mkdir -p /rom /scratch", runtime)
        self.assertIn("touch /rom/in.gba", runtime)
        self.assertIn("chmod 0555 /usr/local/lib/gbl44/controls.sh", runtime)

    def test_control_roms_and_toolchain_are_readable_by_other_users(self) -> None:
        build = "\n".join(self.stages()[0])
        self.assertIn("chmod 0444 /out/arm-swi.gba /out/thumb-swi.gba", build)
        self.assertIn("/out/toolchain.txt", build)
        self.assertRegex(build, r"cmake=%s;gcc=%s;arch=%s")

    def test_controls_script_is_copied_from_the_tracked_path(self) -> None:
        self.assertTrue(CONTROLS_SH.is_file())
        self.assertTrue(os.access(str(CONTROLS_SH), os.X_OK))


ALLOWED_WRITES = {"/rom/in.gba", "/rom/in.sav", "/rom/in.srm", "/usr/local/bin/gbl44-probe",
                  "/etc/gbl44-probe", "/tmp/gbl44-probe", "/scratch/gbl44-probe", "/dev/null"}


class ControlsScriptTests(unittest.TestCase):
    TEXT = CONTROLS_SH.read_text()

    def code(self) -> str:
        return "\n".join(l for l in self.TEXT.splitlines() if not l.lstrip().startswith("#"))

    def test_writes_target_only_named_probe_paths(self) -> None:
        code = self.code().replace("exec 3<>/dev/tcp/192.0.2.1/80", "PROBE")
        targets = re.findall(r">>?\s*(/[^\s;)'\"]+)", code)
        self.assertGreaterEqual(len(targets), 8)
        for target in targets:
            self.assertIn(target, ALLOWED_WRITES)
        for path in ALLOWED_WRITES - {"/dev/null"}:
            self.assertIn(path, code)

    def test_probe_writes_are_zero_byte_appends(self) -> None:
        for match in re.finditer(r"\( (.*?) \) 2>/dev/null", self.code()):
            self.assertRegex(match.group(1), r"^: >> /[a-z/.0-9-]+$")

    def test_no_destructive_or_network_or_printing_tools(self) -> None:
        code = self.code()
        self.assertIsNone(re.search(r"\brm\b", code))
        for word in ("rm -rf", "curl", "wget", "nc ", "ncat", "ssh", "cat ", " od ",
                     "xxd", "hexdump", "head ", "tail ", "set -e", "tee ", "cp ", "mv "):
            self.assertNotIn(word, code)
        self.assertEqual(code.count("/dev/tcp/"), 1)
        self.assertIn("timeout 3 bash -c 'exec 3<>/dev/tcp/192.0.2.1/80'", code)

    def test_prints_the_nine_controls_in_order_and_two_identity_lines(self) -> None:
        ids = re.findall(r"printf 'control ([a-z-]+) %s\\n'", self.TEXT)
        self.assertEqual(ids, list(trace.CONTROL_IDS[1:10]))
        keys = re.findall(r"printf 'identity ([a-z0-9_]+) %s\\n'", self.TEXT)
        self.assertEqual(keys, ["binary_sha256", "toolchain"])
        self.assertEqual(self.TEXT.count("printf "), 11)

    def test_network_denied_needs_connect_failure_and_loopback_only(self) -> None:
        self.assertIn("/sys/class/net/*", self.TEXT)
        self.assertIn('!= lo ]', self.TEXT)
        self.assertIn('"$entry/operstate"', self.TEXT)
        self.assertIn('"$state" != down ]', self.TEXT)

    def test_shm_denied_only_when_not_mounted(self) -> None:
        self.assertIn("/proc/mounts", self.TEXT)
        self.assertIn('"$mount_point" = /dev/shm', self.TEXT)

    def test_decoy_readable_reads_to_dev_null_and_tests_size(self) -> None:
        self.assertIn("[ -s /rom/in.gba ]", self.TEXT)
        self.assertIn("dd if=/rom/in.gba of=/dev/null", self.TEXT)

    def test_script_exits_zero_and_is_posix_sh(self) -> None:
        self.assertTrue(self.TEXT.startswith("#!/bin/sh\n"))
        self.assertTrue(self.TEXT.rstrip().endswith("exit 0"))
        self.assertNotIn("[[", self.TEXT)

    def test_attempt_commands_never_reference_the_controls_script(self) -> None:
        for argv in (container.attempt_wrapper(0, 0, 120, "/rom/in.gba"),
                     container.attempt_wrapper(4, 64, 120, "/rom/in.gba"),
                     container.attempt_wrapper(14, 64, 2, "/usr/local/share/gbl44/arm-swi.gba")):
            joined = " ".join(argv)
            self.assertNotIn("controls.sh", joined)
            self.assertNotIn("/usr/local/lib/gbl44", joined)
        self.assertEqual(container.CONTROLS_COMMAND, ["sh", "/usr/local/lib/gbl44/controls.sh"])

    def good_output(self) -> bytes:
        return "".join(stub.control_lines({"readonly": True, "mounts": [{"readonly": True}],
                                           "network": "none", "ipc": "none"}, "ok"
                                          ) and [l + "\n" for l in stub.control_lines(
                                              {"readonly": True, "mounts": [{"readonly": True}],
                                               "network": "none", "ipc": "none"}, "ok")]
                       ).encode("ascii")

    def test_output_parser_accepts_the_script_shape(self) -> None:
        observed, identity = container.parse_control_output(self.good_output())
        self.assertEqual(list(observed), list(trace.CONTROL_IDS[1:10]))
        self.assertEqual(len(identity["binary_sha256"]), 64)
        self.assertRegex(identity["toolchain"], r"^cmake=")

    def test_output_parser_refuses_one_fault_variants(self) -> None:
        good = self.good_output().decode("ascii").splitlines()
        variants = []
        variants.append(good[1:])
        variants.append([good[1], good[0]] + good[2:])
        variants.append(good[:-1])
        variants.append([good[0].replace("denied", "maybe")] + good[1:])
        variants.append(good[:-2] + ["identity binary_sha256 " + "zz" * 32, good[-1]])
        variants.append(good[:-1] + ["identity toolchain gcc=1"])
        variants.append(good + ["control extra ok"])
        for lines in variants:
            with self.assertRaises(trace.TraceError) as caught:
                container.parse_control_output(("\n".join(lines) + "\n").encode("ascii"))
            self.assertEqual(caught.exception.code, "controls-output-malformed")
        with self.assertRaises(trace.TraceError):
            container.parse_control_output("control é ok\n".encode("utf-8"))


class BuildTests(Workspace):
    def setUp(self) -> None:
        super().setUp()
        self.repo = make_temp_repo(self.tmp / "repo")
        self.commit = commit_files(self.repo, ["scripts/golden-sun/Dockerfile", "README"], "one")
        self.root = self.tmp / "private-root"
        self.client: Optional[container.DockerClient] = None

    def build(self, scenario: str = "ok", transport: Any = None, name: str = "build.json",
              ) -> Dict[str, Any]:
        self.transport_used = transport or self.transport(scenario)
        self.client = container.DockerClient("docker", transport=self.transport_used)
        return container.run_build(self.client, self.repo, self.root, name)

    def log(self) -> List[Dict[str, Any]]:
        return stub.read_log(self.transport_used.state_dir)

    def test_dirty_tree_is_refused_before_any_docker_call(self) -> None:
        (self.repo / "README").write_text("changed\n")
        with self.assertRaises(trace.TraceError) as caught:
            self.build()
        self.assertEqual(caught.exception.code, "tree-dirty")
        self.assertEqual(self.log(), [])
        self.assertFalse(self.root.exists())

    def test_untracked_file_also_refuses(self) -> None:
        (self.repo / "stray.txt").write_text("x\n")
        with self.assertRaises(trace.TraceError) as caught:
            self.build()
        self.assertEqual(caught.exception.code, "tree-dirty")
        self.assertEqual(self.log(), [])

    def test_docker_down_records_a_blocked_receipt(self) -> None:
        receipt = self.build("docker-down")
        self.assertEqual((receipt["outcome"], receipt["blocked_reason"]),
                         ("blocked", "docker-unavailable"))
        self.assertEqual(receipt["task_image_id"], "not-run")
        self.assertEqual(receipt["base_image_digest"], "not-run")
        stored = json.loads((self.root / "build.json").read_text())
        self.assertEqual(stored, receipt)
        self.assertEqual(stat.S_IMODE(os.stat(self.root / "build.json").st_mode), 0o600)
        self.assertFalse((self.root / "build.log").exists())

    def test_missing_and_unpullable_base_is_blocked(self) -> None:
        class NoPull(stub.InProcessTransport):
            def call(self, args: Any, timeout: float, stdin_bytes: Any) -> Any:
                if args[0] == "pull":
                    return 1, b""
                return super().call(args, timeout, stdin_bytes)
        state = self.tmp / "nopull"
        state.mkdir()
        receipt = self.build(transport=NoPull(state, "base-missing"))
        self.assertEqual(receipt["blocked_reason"], "base-image-unavailable")
        self.assertEqual(receipt["base_image_digest"], "not-run")
        self.assertNotIn("build", [entry["args"][0] for entry in self.log()])

    def test_missing_base_that_pulls_proceeds(self) -> None:
        receipt = self.build("base-missing")
        self.assertEqual(receipt["outcome"], "ok")
        self.assertIn("pull", [entry["args"][0] for entry in self.log()])

    def test_failing_build_keeps_a_private_log(self) -> None:
        receipt = self.build("build-fail")
        self.assertEqual(receipt["blocked_reason"], "image-build-failed")
        self.assertEqual(receipt["build_commit"], self.commit)
        self.assertEqual(receipt["base_image_digest"], container.BASE_DIGEST)
        self.assertEqual(receipt["task_image_id"], "not-run")
        log = self.root / "build.log"
        self.assertEqual(stat.S_IMODE(os.stat(log).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.root / "build.json").st_mode), 0o600)

    def test_good_build_records_identity_and_the_argument_list(self) -> None:
        receipt = self.build()
        self.assertEqual(receipt["outcome"], "ok")
        self.assertEqual(receipt["blocked_reason"], "none")
        self.assertEqual(receipt["build_commit"], self.commit)
        self.assertRegex(receipt["base_image_digest"], r"^sha256:[0-9a-f]{64}$")
        self.assertRegex(receipt["task_image_ref"],
                         r"^gamebloke-golden-sun-runner:[0-9a-f]{12}$")
        self.assertEqual(receipt["task_image_ref"].split(":")[1], self.commit[:12])
        self.assertRegex(receipt["task_image_id"], r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(receipt["schema"], "gamebloke.phase44-build/1")
        builds = [e["args"] for e in self.log() if e["args"][0] == "build"]
        self.assertEqual(len(builds), 1)
        args = builds[0]
        self.assertTrue(args[args.index("-f") + 1].endswith("scripts/golden-sun/Dockerfile"))
        self.assertEqual(args[args.index("-t") + 1], receipt["task_image_ref"])
        self.assertEqual(args.count("--label"), 3)
        self.assertIn("gamebloke.commit=" + self.commit, args)
        self.assertEqual(os.path.dirname(os.path.dirname(os.path.dirname(
            args[args.index("-f") + 1]))), args[-1])
        for bad in ("-v", "--volume", "-"):
            self.assertNotIn(bad, args)
        self.assertNotIn(str(self.tmp / "repo"), json.dumps(receipt))

    def test_receipt_is_exclusive_and_private(self) -> None:
        self.build()
        self.assertEqual(stat.S_IMODE(os.stat(self.root / "build.json").st_mode), 0o600)
        with self.assertRaises(trace.TraceError) as caught:
            self.build()
        self.assertEqual(caught.exception.code, "receipt-exists")

    def test_context_is_a_fresh_clone_removed_even_on_failure(self) -> None:
        made: List[str] = []
        original = tempfile.mkdtemp

        def recording(*args: Any, **kwargs: Any) -> str:
            path = original(*args, **kwargs)
            made.append(path)
            return path
        for scenario in ("ok", "build-fail"):
            with unittest.mock.patch.object(tempfile, "mkdtemp", recording):
                self.build(scenario, name=scenario + ".json")
        contexts = [p for p in made if "gamebloke-golden-sun-ctx-" in p]
        self.assertEqual(len(contexts), 2)
        for path in contexts:
            self.assertFalse(os.path.exists(path))
        for entry in self.log():
            self.assertNotEqual(entry["args"][0], "run")

    def test_a_tracked_private_entry_blocks_before_docker_build(self) -> None:
        commit_files(self.repo, ["private/x.txt"], "two")
        receipt = self.build()
        self.assertEqual(receipt["blocked_reason"], "image-build-failed")
        self.assertIn("private entry", (self.root / "build.log").read_text())
        self.assertNotIn("build", [entry["args"][0] for entry in self.log()])

    def test_context_verification_one_fault_cases(self) -> None:
        ok = self.tmp / "ok"
        git(self.repo, "clone", "--quiet", "--no-hardlinks", str(self.repo), str(ok))
        self.assertIsNone(container.verify_context(ok, self.commit))
        self.assertIn("HEAD differs", container.verify_context(ok, "b" * 40))
        shallow = self.tmp / "shallow"
        git(self.repo, "clone", "--quiet", "--depth", "1", "file://" + str(self.repo),
            str(shallow))
        commit_files(self.repo, ["more.txt"], "two")
        deep = self.tmp / "deep"
        git(self.repo, "clone", "--quiet", "--depth", "1", "file://" + str(self.repo), str(deep))
        self.assertIn("shallow", container.verify_context(
            deep, git(self.repo, "rev-parse", "HEAD").strip()))
        nogit = self.tmp / "nogit"
        shutil.copytree(str(ok), str(nogit), ignore=shutil.ignore_patterns(".git"))
        self.assertIn("no .git", container.verify_context(nogit, self.commit))
        (ok / "private").mkdir()
        self.assertIn("private entry", container.verify_context(ok, self.commit))
        (ok / "private").rmdir()
        (ok / "scripts" / "golden-sun" / "Dockerfile").unlink()
        self.assertIn("Dockerfile", container.verify_context(ok, self.commit))

    def test_build_is_registered_private_dependent_and_refuses_in_a_fresh_clone(self) -> None:
        trace.build_parser()
        self.assertIn("build", trace.PRIVATE_DEPENDENT_COMMANDS)
        self.assertIn("controls", trace.PRIVATE_DEPENDENT_COMMANDS)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trace.main(["build", "--private-root", str(self.tmp / "no" / "root"),
                               "--docker", str(self.tmp / "must-not-run")])
        self.assertEqual(code, 2)
        self.assertIn("private-evidence-missing", err.getvalue())

    def test_build_command_prints_the_outcome_line(self) -> None:
        original = container.DockerClient
        transport = self.transport()

        class Faked(original):
            def __init__(self, docker: str = "docker", **kw: Any) -> None:
                super().__init__(docker, transport=transport)
        args = container.argparse.Namespace(docker="docker", private_root=str(self.root),
                                            receipt_name="b.json")
        saved = container.REPO_ROOT
        container.DockerClient = Faked
        container.REPO_ROOT = self.repo
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(container.command_build(args), 0)
        finally:
            container.DockerClient = original
            container.REPO_ROOT = saved
        self.assertEqual(out.getvalue().strip(), "build-outcome: ok")

    def test_receipt_name_must_be_plain(self) -> None:
        for bad in ("../x", "a/b", ""):
            with self.assertRaises(trace.TraceError) as caught:
                self.build(name=bad)
            self.assertEqual(caught.exception.code, "build-receipt-invalid")


class DecoyTests(Workspace):
    def test_decoy_shape_mode_and_removal(self) -> None:
        root = self.tmp / "r"
        root.mkdir()
        with container.make_decoy(str(root), 0o640) as path:
            self.assertTrue(path.endswith(OWNER_LIKE))
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o640)
            self.assertEqual(Path(path).read_bytes(), trace.control_rom_bytes("arm-swi"))
            self.assertRegex(os.path.basename(os.path.dirname(path)), r"^decoy-[0-9a-f]+$")
            self.assertEqual(os.path.dirname(os.path.dirname(path)), str(root))
        self.assertEqual(os.listdir(str(root)), [])

    def test_decoy_removed_when_the_body_raises(self) -> None:
        root = self.tmp / "r"
        root.mkdir()
        with self.assertRaises(RuntimeError):
            with container.make_decoy(str(root), 0o600):
                raise RuntimeError("boom")
        self.assertEqual(os.listdir(str(root)), [])

    def test_modes_with_group_or_other_write_are_refused(self) -> None:
        root = self.tmp / "r"
        root.mkdir()
        for bad in (0o666, 0o620, 0o602, 0o777, -1, 0o1000, True):
            with self.assertRaises(trace.TraceError) as caught:
                with container.make_decoy(str(root), bad):
                    pass
            self.assertEqual(caught.exception.code, "decoy-mode-invalid")
        self.assertEqual(os.listdir(str(root)), [])

    def test_missing_root_is_refused_and_decoys_are_distinct(self) -> None:
        with self.assertRaises(trace.TraceError):
            with container.make_decoy(str(self.tmp / "none"), 0o600):
                pass
        root = self.tmp / "r"
        root.mkdir()
        with container.make_decoy(str(root), 0o600) as one:
            with container.make_decoy(str(root), 0o600) as two:
                self.assertNotEqual(one, two)


class ControlGateTests(GateBase):
    def test_all_deny_passes_in_control_order(self) -> None:
        receipt = self.gate()
        self.assertEqual([r[0] for r in self.rows(receipt)], list(trace.CONTROL_IDS))
        self.assertEqual({r[1] for r in self.rows(receipt)}, {"pass"})
        self.assertEqual((receipt["outcome"], receipt["blocked_reason"]), ("pass", "none"))
        self.assertEqual(receipt["container_user"], "65534:65534")
        self.assertRegex(receipt["identity"]["binary_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(receipt["identity"]["toolchain"],
                         r"^cmake=[A-Za-z0-9.+~-]+;gcc=[A-Za-z0-9.+~-]+;arch=[A-Za-z0-9_.+~-]+$")
        self.assertEqual(receipt["identity"]["build_commit"], COMMIT_A)
        roles = [self.role_of(c) for c in self.creates()]
        self.assertEqual(roles, ["controls", "sensitivity", "parity-arm", "parity-thumb"])

    def test_containers_and_decoys_are_removed_afterwards(self) -> None:
        self.gate()
        self.assertEqual(os.listdir(str(self.root)), [])
        state = json.loads((self.transport_used.state_dir / "state.json").read_text())
        self.assertEqual(state["containers"], {})

    def test_mount_write_ok_fails_first_and_creates_no_real_run(self) -> None:
        receipt = self.gate("mount-write-ok")
        self.assertEqual(self.rows(receipt)[0], ["inspect-config", "pass"])
        self.assertEqual(self.rows(receipt)[1], ["mount-write-denied", "fail"])
        self.assertEqual({r[1] for r in self.rows(receipt)[2:]}, {"not-run"})
        self.assertEqual((receipt["outcome"], receipt["blocked_reason"]),
                         ("blocked", "control-failed"))
        self.assertEqual([self.role_of(c) for c in self.creates()], ["controls", "sensitivity"])

    def test_inspect_mismatches_never_start_the_container(self) -> None:
        for scenario in ("inspect-rw", "bind-rw", "net-bridge"):
            receipt = self.gate(scenario)
            self.assertEqual(self.rows(receipt)[0], ["inspect-config", "fail"], scenario)
            self.assertEqual(receipt["blocked_reason"], "inspect-mismatch")
            self.assertEqual({r[1] for r in self.rows(receipt)[1:]}, {"not-run"})
            names = [entry["args"][0] for entry in self.log()]
            self.assertNotIn("start", names, scenario)
            self.assertEqual(receipt["identity"]["binary_sha256"], "not-run")
            self.assertNotEqual(receipt["inspect_code"], "none")
            self.setUp()

    def test_network_open_and_shm_present_fail_their_rows(self) -> None:
        for scenario, row in (("network-open", "network-denied"), ("shm-present", "shm-absent")):
            receipt = self.gate(scenario)
            failing = [r[0] for r in self.rows(receipt) if r[1] == "fail"]
            self.assertEqual(failing, [row], scenario)
            self.assertEqual(receipt["blocked_reason"], "control-failed")
            index = [r[0] for r in self.rows(receipt)].index(row)
            self.assertEqual({r[1] for r in self.rows(receipt)[index + 1:]}, {"not-run"})
            self.setUp()

    def test_unreadable_retries_as_root_then_blocks(self) -> None:
        receipt = self.gate("unreadable")
        self.assertEqual(receipt["blocked_reason"], "rom-unreadable-in-container")
        self.assertEqual(receipt["container_user"], "0:0")
        self.assertEqual([self.role_of(c) for c in self.creates() if
                          self.role_of(c).startswith("controls")],
                         ["controls", "controls-root"])
        users = [c[c.index("--user") + 1] for c in self.creates()
                 if self.role_of(c).startswith("controls")]
        self.assertEqual(users, ["65534:65534", "0:0"])
        self.assertEqual(self.rows(receipt)[9], ["decoy-readable", "fail"])
        self.assertEqual({r[1] for r in self.rows(receipt)[10:]}, {"not-run"})

    def test_unreadable_for_65534_only_passes_as_root(self) -> None:
        lines = [l + "\n" for l in stub.control_lines(
            {"readonly": True, "mounts": [{"readonly": True}], "network": "none",
             "ipc": "none"}, "unreadable")]
        path = self.outputs / "controls.out"
        path.write_text("".join(lines))
        receipt = self.gate(extra={"GBL_STUB_OUT_ROLE_CONTROLS": str(path)})
        self.assertEqual((receipt["outcome"], receipt["container_user"]), ("pass", "0:0"))
        self.assertEqual({r[1] for r in self.rows(receipt)}, {"pass"})
        users = {c[c.index("--user") + 1] for c in self.creates()
                 if self.role_of(c) in ("parity-arm-root", "parity-thumb-root", "controls-root")}
        self.assertEqual(users, {"0:0"})

    def test_other_failures_never_trigger_the_user_retry(self) -> None:
        for scenario in ("mount-write-ok", "network-open", "inspect-rw"):
            self.gate(scenario)
            roles = [self.role_of(c) for c in self.creates()]
            self.assertNotIn("controls-root", roles, scenario)
            self.setUp()

    def test_docker_down_blocks_with_all_rows_not_run(self) -> None:
        receipt = self.gate("docker-down")
        self.assertEqual(receipt["blocked_reason"], "docker-unavailable")
        self.assertEqual({r[1] for r in self.rows(receipt)}, {"not-run"})
        self.assertEqual({e["args"][0] for e in self.log()}, {"version"})
        self.assertEqual(receipt["container_user"], "not-run")

    def test_every_container_uses_the_invariant_arguments_and_only_decoy_paths(self) -> None:
        self.gate()
        root = os.path.realpath(str(self.root))
        reference = mask_args(container.create_argv(
            NAME, self.ref, "/p/decoy-x/" + OWNER_LIKE, "65534:65534", COMMAND))
        sources = []
        for argv in self.creates():
            full = ["docker"] + argv
            if self.role_of(argv) == "sensitivity":
                continue
            cut = full.index(self.ref) + 1
            self.assertEqual(mask_args(full[:cut]), reference[:cut])
            mount = full[full.index("--mount") + 1]
            src = re.search(r'"src=([^"]+)"', mount).group(1)
            sources.append(src)
            self.assertTrue(src.startswith(root + "/decoy-"))
            for token in full[cut:] + [src]:
                if token.startswith("/"):
                    self.assertTrue(token.startswith(root + "/decoy-") or token.startswith(
                        ("/usr/local/", "/rom/", "/scratch")), token)
            self.assertNotIn("owner-roms", " ".join(full))
        self.assertEqual(len(set(sources)), 1)

    def test_identical_outputs_pass_both_parity_rows(self) -> None:
        host = FakeHost()
        receipt = self.gate(host=host)
        self.assertEqual(self.rows(receipt)[-2:], [["parity-arm-swi", "pass"],
                                                   ["parity-thumb-swi", "pass"]])
        self.assertEqual(len(host.calls), 2)
        for argv in host.calls:
            self.assertEqual(argv[argv.index("--trace-mask") + 1], "14")
            self.assertEqual(argv[argv.index("--trace-capacity") + 1], "64")
            self.assertEqual(argv[argv.index("--frames") + 1], "2")
        self.assertEqual(receipt["parity"], {"parity-arm-swi": "ok", "parity-thumb-swi": "ok"})

    def test_one_fault_parity_differences_fail_that_isa_row(self) -> None:
        faults = ("cycles", "instructions", "reason", "rom", "opcode", "trace-count")
        for isa, row in (("arm", "parity-arm-swi"), ("thumb", "parity-thumb-swi")):
            for fault in faults:
                receipt = self.gate(host=FakeHost(fault, isa))
                failing = [r[0] for r in self.rows(receipt) if r[1] == "fail"]
                self.assertEqual(failing, [row], (isa, fault))
                self.assertEqual(receipt["blocked_reason"], "parity-failed", (isa, fault))
                if isa == "arm":
                    self.assertEqual(self.rows(receipt)[-1], ["parity-thumb-swi", "not-run"])
                self.setUp()

    def test_missing_canned_output_fails_parity_not_the_gate(self) -> None:
        receipt = self.gate(canned=False)
        self.assertEqual(receipt["blocked_reason"], "parity-failed")
        self.assertEqual(self.rows(receipt)[-2][1], "fail")

    def test_parity_difference_names_the_field(self) -> None:
        def obs(**over: Any) -> Dict[str, Any]:
            attempt = {"status": "GUEST_STOP", "reason": "r", "cycles": "1",
                       "instructions": "1", "rom_sha256": "a"}
            attempt.update(over)
            return {"attempt": attempt, "exception": {"opcode": "x"}, "trace": {"records": 1}}
        self.assertIsNone(container.parity_difference(obs(), obs()))
        self.assertEqual(container.parity_difference(obs(), obs(cycles="2")), "cycles")
        other = obs()
        other["trace"] = None
        self.assertEqual(container.parity_difference(obs(), other), "trace-count")

    def test_controls_receipt_renders_into_observation_fields(self) -> None:
        receipt = self.gate()
        fields = container.observation_fields(receipt)
        self.assertEqual(fields["controls"], trace._controls_rows(all_pass=True))
        self.assertEqual(fields["identity"]["container_user"], "65534:65534")
        self.assertIsNone(fields["blocked_reason"])
        obs = trace.synthetic_observation("executed-arm")
        obs["identity"].update(fields["identity"])
        obs["controls"] = fields["controls"]
        self.assertIs(trace._check_observation(obs), obs)
        failing = self.gate("mount-write-ok")
        fields = container.observation_fields(failing)
        self.assertEqual(fields["controls"], trace._controls_rows("mount-write-denied"))
        self.assertEqual(fields["blocked_reason"], "control-failed")
        down = container.observation_fields(self.gate("docker-down"))
        self.assertEqual(down["identity"], {})

    def test_no_real_rom_parameter_exists(self) -> None:
        import inspect
        names = set(inspect.signature(container.run_controls).parameters)
        self.assertEqual(names, {"client", "build_receipt", "private_root", "host_runner",
                                 "decoy_mode"})

    def test_invalid_build_receipts_are_refused(self) -> None:
        client = container.DockerClient("docker", transport=self.transport())
        for bad in (None, {}, dict(self.receipt, outcome="blocked"),
                    dict(self.receipt, task_image_id="x"),
                    dict(self.receipt, task_image_ref="ubuntu:26.04"),
                    dict(self.receipt, build_commit="abc")):
            with self.assertRaises(trace.TraceError) as caught:
                container.run_controls(client, bad, self.root, FakeHost())
            self.assertEqual(caught.exception.code, "build-receipt-invalid")

    def test_command_writes_a_private_receipt_and_prints_the_outcome(self) -> None:
        root = self.tmp / "private-phase"
        root.mkdir()
        (root / "build.json").write_text(json.dumps(self.receipt))
        runner = self.tmp / "host-runner"
        runner.write_text("#!/bin/sh\nexit 0\n")
        runner.chmod(0o755)
        original = container.DockerClient
        transport = self.transport("ok", extra=dict(self.roles))
        base = container.DockerClient("docker", transport=transport)
        base.run(["build", "-f", "Dockerfile", "--label", container.TASK_LABEL, "-t", self.ref,
                  "ctx"])

        class Faked(original):
            def __init__(self, docker: str = "docker", **kw: Any) -> None:
                super().__init__(docker, transport=transport)
        saved = container.run_controls
        container.DockerClient = Faked
        container.run_controls = lambda c, b, r, h, m: saved(c, b, r, FakeHost(), m)
        args = container.argparse.Namespace(
            docker="docker", private_root=str(root), build_receipt="build.json",
            receipt_name="controls.json", host_runner=str(runner), decoy_mode="644")
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(container.command_controls(args), 0)
            self.assertEqual(out.getvalue().strip(), "controls-outcome: pass user=65534:65534")
            self.assertEqual(stat.S_IMODE(os.stat(root / "controls.json").st_mode), 0o600)
            stored = json.loads((root / "controls.json").read_text())
            self.assertEqual(stored["schema"], "gamebloke.phase44-controls/1")
            self.assertNotIn(str(root), json.dumps(stored))
            with self.assertRaises(trace.TraceError) as caught:
                container.command_controls(args)
            self.assertEqual(caught.exception.code, "receipt-exists")
            args.decoy_mode = "9"
            with self.assertRaises(trace.TraceError) as caught:
                container.command_controls(args)
            self.assertEqual(caught.exception.code, "decoy-mode-invalid")
            args.decoy_mode = "644"
            args.host_runner = str(self.tmp / "absent")
            with self.assertRaises(trace.TraceError) as caught:
                container.command_controls(args)
            self.assertEqual(caught.exception.code, "host-runner-missing")
        finally:
            container.DockerClient = original
            container.run_controls = saved


class SensitivityControlTests(GateBase):
    def test_every_denial_probe_can_succeed_when_unprotected(self) -> None:
        receipt = self.gate()
        self.assertEqual(list(receipt["sensitivity"]), list(trace.CONTROL_IDS[1:8]))
        self.assertEqual(set(receipt["sensitivity"].values()), {"ok"})
        self.assertEqual({r[1] for r in self.rows(receipt)}, {"pass"})

    def test_vacuous_probe_fails_the_first_affected_row(self) -> None:
        receipt = self.gate("sensitivity-vacuous")
        self.assertEqual(self.rows(receipt)[1], ["mount-write-denied", "fail"])
        self.assertEqual(receipt["blocked_reason"], "control-failed")
        self.assertEqual(receipt["outcome"], "blocked")
        self.assertEqual({r[1] for r in self.rows(receipt)[2:]}, {"not-run"})
        self.assertEqual(set(receipt["sensitivity"].values()), {"denied"})
        self.assertEqual(receipt["real_observed"]["mount-write-denied"], "denied")
        self.assertNotIn("parity-arm", [self.role_of(c) for c in self.creates()])

    def test_one_dead_probe_fails_exactly_its_row(self) -> None:
        # The sensitivity container reports a live probe for every row except the tmp one.
        lines = [l + "\n" for l in stub.control_lines(
            {"readonly": False, "mounts": [{"readonly": False}], "network": "bridge",
             "ipc": "private"}, "ok")]
        lines = [l.replace("control tmp-write-denied ok", "control tmp-write-denied denied")
                 for l in lines]
        path = self.outputs / "sensitivity.out"
        path.write_text("".join(lines))
        receipt = self.gate(extra={"GBL_STUB_OUT_ROLE_SENSITIVITY": str(path)})
        failing = [r[0] for r in self.rows(receipt) if r[1] == "fail"]
        self.assertEqual(failing, ["tmp-write-denied"])
        self.assertEqual(self.rows(receipt)[1:5], [[i, "pass"] for i in (
            "mount-write-denied", "sibling-sav-denied", "sibling-srm-denied",
            "rootfs-write-denied")])

    def test_sensitivity_create_arguments_weaken_only_the_listed_protections(self) -> None:
        self.gate()
        sens = [c for c in self.creates() if self.role_of(c) == "sensitivity"]
        self.assertEqual(len(sens), 1)
        full = ["docker"] + sens[0]
        self.assertEqual(full[full.index("--user") + 1], "0:0")
        self.assertNotIn("--read-only", full)
        self.assertNotIn("--ipc", full)
        self.assertNotIn("--cap-drop", full)
        self.assertEqual(full[full.index("--network") + 1], "bridge")
        mount = full[full.index("--mount") + 1]
        self.assertFalse(mount.endswith(",readonly"))
        src = re.search(r'"src=([^"]+)"', mount).group(1)
        self.assertTrue(src.startswith(os.path.realpath(str(self.root)) + "/decoy-"))
        self.assertNotIn("owner-roms", src)
        expected = container.create_argv(full[full.index("--name") + 1], self.ref, src, "0:0",
                                         container.CONTROLS_COMMAND)
        expected.remove("--read-only")
        index = expected.index("--ipc")
        del expected[index:index + 2]
        index = expected.index("--cap-drop")
        del expected[index:index + 2]
        expected[expected.index("--network") + 1] = "bridge"
        index = expected.index("--mount") + 1
        expected[index] = expected[index][:-len(",readonly")]
        self.assertEqual(full, expected)
        for kept in ("--pids-limit", "--cpus", "--memory", "--log-driver", "--tmpfs",
                     "--security-opt"):
            self.assertIn(kept, full)

    def test_a_non_decoy_sensitivity_source_is_a_harness_refusal(self) -> None:
        real = container.make_decoy
        bogus = self.tmp / "elsewhere"
        bogus.mkdir()
        bogus_file = bogus / OWNER_LIKE
        bogus_file.write_bytes(b"x")
        calls = []

        @contextlib.contextmanager
        def swapped(root: Any, mode: int) -> Any:
            calls.append(1)
            if len(calls) == 2:
                yield str(bogus_file)
            else:
                with real(root, mode) as path:
                    yield path
        container.make_decoy = swapped
        try:
            with self.assertRaises(trace.TraceError) as caught:
                self.gate()
        finally:
            container.make_decoy = real
        self.assertEqual(caught.exception.code, "sensitivity-real-path")
        for argv in self.creates():
            self.assertNotIn(str(bogus_file), " ".join(argv))
        self.assertEqual(os.listdir(str(self.root)), [])
        state = json.loads((self.transport_used.state_dir / "state.json").read_text())
        self.assertEqual(state["containers"], {})

    def test_the_sensitivity_decoy_is_a_separate_fresh_decoy_removed_afterwards(self) -> None:
        self.gate()
        sources = {}
        for argv in self.creates():
            mount = argv[argv.index("--mount") + 1]
            sources[self.role_of(argv)] = re.search(r'"src=([^"]+)"', mount).group(1)
        self.assertNotEqual(sources["sensitivity"], sources["controls"])
        for path in sources.values():
            self.assertFalse(os.path.exists(path))
        self.assertEqual(os.listdir(str(self.root)), [])

    def test_sensitivity_runs_after_the_controls_start_and_before_parity(self) -> None:
        self.gate()
        order = []
        for entry in self.log():
            args = entry["args"]
            if args[0] == "start":
                order.append(self.role_of(["x", "--name", args[-1]]))
        self.assertEqual(order, ["controls", "sensitivity", "parity-arm", "parity-thumb"])


class RunBase(GateBase):
    """A temporary repository layout, a synthetic ROM stand-in and a built stub image."""

    def setUp(self) -> None:
        super().setUp()
        self.repo = make_temp_repo(self.tmp / "repo")
        self.commit = commit_files(self.repo, ["src/a.c", "docs/n.md",
                                               "scripts/golden-sun/Dockerfile"], "init")
        self.receipt["build_commit"] = self.commit
        self.rom_dir = self.repo / container.ROM_DIR
        self.rom_dir.mkdir(parents=True)
        self.rom = self.rom_dir / container.ROM_FILENAME
        self.rom.write_bytes(trace.control_rom_bytes("arm-swi"))
        os.chmod(str(self.rom), 0o644)
        self.rom_path = os.path.join(os.path.realpath(str(self.repo)), container.ROM_REL)
        self.out = io.StringIO()

    def write_receipt(self, doc: Optional[Dict[str, Any]] = None) -> None:
        (self.root / "build.json").write_text(json.dumps(doc or self.receipt))

    def args(self, **over: Any) -> Any:
        values: Dict[str, Any] = dict(
            docker="docker", private_root=str(self.root), repo_root=str(self.repo),
            rom=container.ROM_REL, build_receipt="build.json",
            prelaunch_name="controls-prelaunch.json", observation_name="observation.json",
            evidence_dir="evidence", host_runner=FakeHost(), record_rom_digest=False,
            gate_only=False)
        values.update(over)
        return container.argparse.Namespace(**values)

    def client(self, scenario: str = "ok", build: bool = True,
               extra: Optional[Dict[str, str]] = None) -> Any:
        env = dict(self.roles)
        env.update(extra or {})
        self.transport_used = self.transport(scenario, extra=env)
        client = container.DockerClient("docker", transport=self.transport_used)
        if build and scenario != "docker-down":
            status, _out = client.run(["build", "-f", "Dockerfile", "--label",
                                       container.TASK_LABEL, "-t", self.ref, "ctx"])
            self.assertEqual(status, 0)
        return client

    def run_args(self, client: Any, **over: Any) -> Any:
        """(exit code or the refusal) and stdout/stderr text of one run invocation."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code: Any = container.execute_run(client, self.args(**over))
            except trace.TraceError as exc:
                code = exc
        self.stdout, self.stderr = out.getvalue(), err.getvalue()
        return code

    def observation(self, name: str = "observation.json") -> Dict[str, Any]:
        return json.loads((self.root / name).read_text())

    def assert_valid_record(self, obs: Dict[str, Any]) -> str:
        done = container.finalize_cleanup(obs)
        text = trace.render_record(done)
        trace.validate_record(text)
        return text

    def real_sources(self) -> List[str]:
        found = []
        for args in self.creates():
            for mount in stub.parse_create(args[1:])["mounts"]:
                if mount["src"] == self.rom_path:
                    found.append(mount["src"])
        return found


class RunGateTests(RunBase):
    def test_guard_admits_only_the_exact_text(self) -> None:
        self.assertEqual(container.validate_rom_path(self.repo, container.ROM_REL),
                         self.rom_path)

    def test_guard_refuses_every_other_spelling(self) -> None:
        other = container.ROM_DIR + "/Synthetic Other Title (XX).gba"
        stem = container.ROM_DIR + "/Golden Sun (USA, Europe)"
        texts = [other, stem + ".agb", stem + ".bin", stem + ".sav", stem + ".srm",
                 stem + ".GBA", stem.lower() + ".gba",
                 container.ROM_DIR + "/sub/" + container.ROM_FILENAME,
                 container.ROM_DIR + "/../gameplay-test/" + container.ROM_FILENAME,
                 "../" + container.ROM_REL, "/" + container.ROM_REL, self.rom_path,
                 container.ROM_REL + "/", "./" + container.ROM_REL, container.ROM_DIR,
                 "", " " + container.ROM_REL, container.ROM_REL + "\n", None, 5]
        for text in texts:
            with self.subTest(text=text):
                with self.assertRaises(trace.TraceError) as caught:
                    container.validate_rom_path(self.repo, text)
                self.assertEqual(caught.exception.code, "rom-not-authorized")

    def test_guard_refuses_a_directory_and_a_symlink(self) -> None:
        self.rom.unlink()
        self.rom.mkdir()
        with self.assertRaises(trace.TraceError) as caught:
            container.validate_rom_path(self.repo, container.ROM_REL)
        self.assertEqual(caught.exception.code, "rom-not-authorized")
        self.rom.rmdir()
        elsewhere = self.tmp / "elsewhere.gba"
        elsewhere.write_bytes(b"x" * 0xC0)
        self.rom.symlink_to(elsewhere)
        with self.assertRaises(trace.TraceError) as caught:
            container.validate_rom_path(self.repo, container.ROM_REL)
        self.assertEqual(caught.exception.code, "rom-not-authorized")

    def test_guard_refuses_a_symlinked_directory_component(self) -> None:
        self.rom.unlink()
        self.rom_dir.rmdir()
        real = self.tmp / "real-dir"
        real.mkdir()
        self.rom_dir.symlink_to(real, target_is_directory=True)
        with self.assertRaises(trace.TraceError) as caught:
            container.validate_rom_path(self.repo, container.ROM_REL)
        self.assertEqual(caught.exception.code, "rom-not-authorized")

    def test_guard_and_stat_never_list_or_open(self) -> None:
        def boom(*_a: Any, **_k: Any) -> Any:
            raise AssertionError("forbidden file system call")

        import glob as globmod
        targets = [(os, "listdir"), (os, "scandir"), (os, "walk"), (globmod, "glob"),
                   (globmod, "iglob"), (Path, "iterdir"), (Path, "glob"), (Path, "rglob"),
                   (Path, "open"), (Path, "read_bytes"), (Path, "read_text"),
                   (os, "open"), (shutil, "copyfile")]
        patches = [unittest.mock.patch.object(mod, name, boom) for mod, name in targets]
        patches.append(unittest.mock.patch("builtins.open", boom))
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            for present in (True, False):
                if not present:
                    os.unlink(str(self.rom))
                path = container.validate_rom_path(self.repo, container.ROM_REL)
                info = container.stat_rom(path)
                self.assertEqual(info is not None, present)

    def test_stat_reports_size_mode_and_mtime_only(self) -> None:
        info = container.stat_rom(self.rom_path)
        self.assertEqual(info["size"], 512)
        self.assertEqual(info["mode"], 0o644)
        self.assertEqual(info["mtime_ns"], os.lstat(str(self.rom)).st_mtime_ns)
        self.assertTrue(info["size_plausible"])
        self.assertIsNone(container.stat_rom(str(self.tmp / "absent")))
        for size in (0xC0 - 2, 0xC1 + 0x100, 32 * 1024 * 1024 + 2):
            self.rom.write_bytes(b"\x00" * size)
            self.assertFalse(container.stat_rom(self.rom_path)["size_plausible"], size)

    def test_ready_gate_uses_decoys_only(self) -> None:
        self.write_receipt()
        code = self.run_args(self.client(), gate_only=True)
        self.assertEqual(code, 0)
        self.assertEqual(self.stdout, "gate-outcome: ready\n")
        self.assertEqual(self.real_sources(), [])
        roles = [self.role_of(c) for c in self.creates()]
        self.assertEqual(roles, ["controls", "sensitivity", "parity-arm", "parity-thumb"])
        for args in self.creates():
            for mount in stub.parse_create(args[1:])["mounts"]:
                self.assertRegex(mount["src"], r"/decoy-[0-9a-f]+/")

    def blocked(self, scenario: str = "ok", receipt: Any = "default", **over: Any) -> str:
        if receipt == "default":
            self.write_receipt()
        elif receipt is not None:
            self.write_receipt(receipt)
        code = self.run_args(self.client(scenario, build=scenario != "docker-down"), **over)
        self.assertEqual(code, 0, self.stderr)
        obs = self.observation()
        self.assertEqual(obs["outcome"], "blocked")
        self.assertEqual(obs["attempts"], [])
        self.assertEqual(obs["cleanup"], "pending")
        self.assert_valid_record(obs)
        self.assertEqual(self.real_sources(), [])
        for entry in self.log():
            self.assertNotIn(self.rom_path, " ".join(entry["args"]))
        self.assertIn("run-outcome: blocked reason=" + obs["blocked_reason"], self.stdout)
        return obs["blocked_reason"]

    def test_docker_down_records_docker_unavailable(self) -> None:
        reason = self.blocked("docker-down")
        self.assertEqual(reason, "docker-unavailable")
        obs = self.observation()
        self.assertEqual({r["result"] for r in obs["controls"]}, {"not-run"})
        self.assertEqual(obs["identity"], {})

    def test_missing_or_blocked_build_receipt(self) -> None:
        self.assertEqual(self.blocked(receipt=None), "image-build-failed")
        self.assertEqual(self.observation()["identity"], {})
        for name in ("observation.json", "controls-prelaunch.json"):
            (self.root / name).unlink()
        recorded = dict(self.receipt, outcome="blocked", blocked_reason="base-image-unavailable",
                        task_image_ref="not-run", task_image_id="not-run")
        self.assertEqual(self.blocked(receipt=recorded), "base-image-unavailable")
        for name in ("observation.json", "controls-prelaunch.json"):
            (self.root / name).unlink()
        failed = dict(recorded, blocked_reason="image-build-failed")
        self.assertEqual(self.blocked(receipt=failed), "image-build-failed")
        self.assertEqual(self.observation()["identity"]["build_commit"], self.commit)

    def test_receipt_image_id_mismatch_or_absent_image(self) -> None:
        wrong = dict(self.receipt, task_image_id="sha256:" + "0" * 64)
        self.assertEqual(self.blocked(receipt=wrong), "image-build-failed")
        for name in ("observation.json", "controls-prelaunch.json"):
            (self.root / name).unlink()
        self.write_receipt()
        client = self.client(build=False)
        self.assertEqual(self.run_args(client), 0)
        self.assertEqual(self.observation()["blocked_reason"], "image-build-failed")
        self.assertEqual(self.creates(), [])

    def test_stale_image_is_a_refusal_with_no_record(self) -> None:
        self.write_receipt()
        commit_files(self.repo, ["src/b.c"], "change a binary input")
        code = self.run_args(self.client())
        self.assertIsInstance(code, trace.TraceError)
        self.assertEqual(code.code, "image-stale")
        self.assertEqual(code.exit_code, 2)
        self.assertEqual(self.creates(), [])
        self.assertFalse((self.root / "observation.json").exists())
        gate = self.run_args(self.client(), gate_only=True)
        self.assertEqual(gate.code, "image-stale")
        self.assertFalse((self.root / "controls-prelaunch.json").exists())

    def test_a_docs_only_change_is_not_stale(self) -> None:
        self.write_receipt()
        commit_files(self.repo, ["docs/other.md"], "docs only")
        self.assertFalse(container.binary_inputs_changed(self.commit, self.repo))
        self.assertEqual(self.run_args(self.client(), gate_only=True), 0)
        self.assertEqual(self.stdout, "gate-outcome: ready\n")

    def test_every_binary_input_path_counts(self) -> None:
        for index, name in enumerate(("include/x.h", "runner/r.c", "CMakeLists.txt",
                                      "CMakePresets.json", "cmake/m.cmake",
                                      "third_party/t.c", "scripts/golden-sun/controls.sh")):
            commit_files(self.repo, [name], "input %d" % index)
            self.assertTrue(container.binary_inputs_changed(self.commit, self.repo), name)
        with self.assertRaises(trace.TraceError):
            container.binary_inputs_changed("zz", self.repo)

    def test_control_failures_are_recorded_with_mapped_reasons(self) -> None:
        cases = (("mount-write-ok", "control-failed"), ("network-open", "control-failed"),
                 ("inspect-rw", "inspect-mismatch"), ("unreadable", "rom-unreadable-in-container"))
        for scenario, reason in cases:
            with self.subTest(scenario=scenario):
                self.setUp()
                self.assertEqual(self.blocked(scenario), reason)

    def test_inspect_mismatch_identity_keeps_digest_and_toolchain_not_run(self) -> None:
        self.assertEqual(self.blocked("inspect-rw"), "inspect-mismatch")
        obs = self.observation()
        self.assertNotIn("binary_sha256", obs["identity"])
        self.assertNotIn("toolchain", obs["identity"])
        text = self.assert_valid_record(obs)
        self.assertIn("binary_sha256: not-run", text)
        self.assertIn("task_image_id: sha256:", text)

    def test_parity_failure_is_recorded(self) -> None:
        self.write_receipt()
        code = self.run_args(self.client(), host_runner=FakeHost("cycles"))
        self.assertEqual(code, 0, self.stderr)
        self.assertEqual(self.observation()["blocked_reason"], "parity-failed")
        self.assert_valid_record(self.observation())
        self.assertEqual(self.real_sources(), [])

    def test_missing_rom_is_decided_after_the_controls_pass(self) -> None:
        self.rom.unlink()
        self.assertEqual(self.blocked(), "rom-missing")
        obs = self.observation()
        self.assertEqual({r["result"] for r in obs["controls"]}, {"pass"})
        self.assertEqual(len(self.creates()), 4)

    def test_decoy_mirrors_the_rom_mode_or_defaults_to_0600(self) -> None:
        real = container.make_decoy
        modes: List[int] = []

        def spy(root: Any, mode: int) -> Any:
            modes.append(mode)
            return real(root, mode)

        os.chmod(str(self.rom), 0o664)
        self.write_receipt()
        with unittest.mock.patch.object(container, "make_decoy", spy):
            self.run_args(self.client(), gate_only=True)
        self.assertEqual(set(modes), {0o644})
        modes.clear()
        self.rom.unlink()
        for name in ("controls-prelaunch.json",):
            (self.root / name).unlink()
        with unittest.mock.patch.object(container, "make_decoy", spy):
            self.run_args(self.client(), gate_only=True)
        self.assertEqual(set(modes), {0o600})

    def test_unreadable_decoy_mirroring_a_mode_zero_rom_blocks(self) -> None:
        os.chmod(str(self.rom), 0o000)
        self.assertEqual(self.blocked("unreadable"), "rom-unreadable-in-container")

    def test_run_prints_no_path_and_no_raw_output(self) -> None:
        self.write_receipt()
        self.run_args(self.client(), gate_only=True)
        for text in (self.stdout, self.stderr):
            self.assertNotIn(self.rom_path, text)
            self.assertNotIn(str(self.repo), text)
            self.assertNotIn("decoy", text)
        refused = self.run_args(self.client(build=False), rom="x.gba")
        self.assertEqual(refused.code, "rom-not-authorized")
        self.assertEqual(self.log(), [])

    def test_refused_rom_text_makes_no_docker_call(self) -> None:
        client = self.client(build=False)
        for text in (container.ROM_DIR + "/Synthetic Other Title (XX).gba",
                     container.ROM_DIR + "/Golden Sun (USA, Europe).agb"):
            code = self.run_args(client, rom=text)
            self.assertEqual(code.code, "rom-not-authorized")
        self.assertEqual(self.log(), [])

    def test_blocked_gate_makes_no_start_of_a_real_container(self) -> None:
        self.write_receipt()
        self.run_args(self.client("mount-write-ok"))
        names = [e["args"][0] for e in self.log()]
        self.assertNotIn("kill", names)
        for args in self.creates():
            self.assertNotEqual(self.role_of(args)[:7], "attempt")

    def test_render_and_validate_every_blocked_kind(self) -> None:
        kinds = []
        for scenario in ("docker-down", "mount-write-ok", "inspect-rw", "unreadable"):
            self.setUp()
            kinds.append(self.blocked(scenario))
        self.assertEqual(kinds, ["docker-unavailable", "control-failed", "inspect-mismatch",
                                 "rom-unreadable-in-container"])


class PrelaunchReuseTests(RunBase):
    def completed(self, client: Any, args: Any, root: Any, ready: Any, path: Any) -> int:
        path.write_text(json.dumps({"stand-in": True}))
        print("run-outcome: executed needs-driver=no")
        return 0

    def run_reusing(self, client: Any, **over: Any) -> Any:
        with unittest.mock.patch.object(container, "complete_run", self.completed):
            return self.run_args(client, **over)

    def test_gate_only_writes_the_receipt_and_no_observation(self) -> None:
        self.write_receipt()
        self.assertEqual(self.run_args(self.client(), gate_only=True), 0)
        path = self.root / "controls-prelaunch.json"
        self.assertEqual(stat.S_IMODE(os.stat(str(path)).st_mode), 0o600)
        doc = json.loads(path.read_text())
        self.assertEqual((doc["outcome"], doc["container_user"]), ("pass", "65534:65534"))
        self.assertEqual(doc["rom"]["size"], 512)
        self.assertFalse((self.root / "observation.json").exists())
        self.assertEqual(self.real_sources(), [])

    def test_a_following_full_run_reuses_the_receipt_untouched(self) -> None:
        self.write_receipt()
        self.run_args(self.client(), gate_only=True)
        path = self.root / "controls-prelaunch.json"
        before = (path.read_bytes(), os.stat(str(path)).st_mtime_ns)
        self.assertEqual(self.run_reusing(self.client()), 0, self.stderr)
        self.assertEqual((path.read_bytes(), os.stat(str(path)).st_mtime_ns), before)
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=no\n")
        self.assertTrue((self.root / "observation.json").exists())

    def test_a_full_run_without_a_receipt_writes_it_exclusively(self) -> None:
        self.write_receipt()
        self.assertEqual(self.run_reusing(self.client()), 0, self.stderr)
        path = self.root / "controls-prelaunch.json"
        self.assertEqual(stat.S_IMODE(os.stat(str(path)).st_mode), 0o600)
        self.assertEqual(json.loads(path.read_text())["outcome"], "pass")

    def test_a_differing_gate_result_is_a_prelaunch_mismatch(self) -> None:
        self.write_receipt()
        self.run_args(self.client(), gate_only=True)
        path = self.root / "controls-prelaunch.json"
        original = path.read_text()
        edits = (lambda d: d.update(container_user="0:0"),
                 lambda d: d.update(outcome="blocked"),
                 lambda d: d["rom"].update(mtime_ns=d["rom"]["mtime_ns"] + 1),
                 lambda d: d["rom"].update(size=514),
                 lambda d: d["rom"].update(mode=0o600),
                 lambda d: d.update(task_image_id="sha256:" + "1" * 64))
        for edit in edits:
            doc = json.loads(original)
            edit(doc)
            path.write_text(json.dumps(doc))
            client = self.client()
            code = self.run_reusing(client)
            self.assertIsInstance(code, trace.TraceError)
            self.assertEqual(code.code, "prelaunch-mismatch")
            self.assertEqual(code.exit_code, 2)
            self.assertEqual(self.real_sources(), [])
            self.assertFalse((self.root / "observation.json").exists())
        path.write_text(original)

    def test_a_changed_rom_stat_after_gate_only_is_a_mismatch(self) -> None:
        self.write_receipt()
        self.run_args(self.client(), gate_only=True)
        os.utime(str(self.rom), (1, 1))
        code = self.run_reusing(self.client())
        self.assertEqual(code.code, "prelaunch-mismatch")

    def test_gate_only_with_an_existing_receipt_is_refused(self) -> None:
        self.write_receipt()
        self.run_args(self.client(), gate_only=True)
        code = self.run_args(self.client(), gate_only=True)
        self.assertEqual(code.code, "evidence-exists")

    def test_a_full_run_with_an_existing_observation_is_refused(self) -> None:
        self.write_receipt()
        (self.root / "observation.json").write_text("{}")
        code = self.run_reusing(self.client(build=False))
        self.assertEqual(code.code, "evidence-exists")
        self.assertEqual(self.log(), [])

    def test_gate_only_blocked_writes_receipt_and_observation(self) -> None:
        self.write_receipt()
        self.assertEqual(self.run_args(self.client("mount-write-ok"), gate_only=True), 0)
        self.assertEqual(self.stdout, "gate-outcome: blocked reason=control-failed\n")
        doc = json.loads((self.root / "controls-prelaunch.json").read_text())
        self.assertEqual((doc["outcome"], doc["blocked_reason"]), ("blocked", "control-failed"))
        obs = self.observation()
        self.assertEqual(obs["blocked_reason"], "control-failed")
        self.assertEqual(stat.S_IMODE(os.stat(str(self.root / "observation.json")).st_mode),
                         0o600)
        self.assert_valid_record(obs)

    def test_a_blocked_full_run_matches_its_blocked_receipt(self) -> None:
        self.write_receipt()
        self.run_args(self.client("mount-write-ok"), gate_only=True)
        (self.root / "observation.json").unlink()
        self.assertEqual(self.run_args(self.client("mount-write-ok")), 0, self.stderr)
        self.assertEqual(self.stdout, "run-outcome: blocked reason=control-failed\n")

    def test_names_and_defaults(self) -> None:
        parser = trace.build_parser()
        ns = parser.parse_args(["run"])
        self.assertEqual((ns.prelaunch_name, ns.observation_name, ns.evidence_dir,
                          ns.build_receipt), ("controls-prelaunch.json", "observation.json",
                                              "evidence", "build.json"))
        self.assertEqual(ns.rom, container.ROM_REL)
        self.assertFalse(ns.gate_only)
        self.assertIn("run", trace.PRIVATE_DEPENDENT_COMMANDS)
        self.write_receipt()
        self.run_args(self.client(), gate_only=True, prelaunch_name="pre.json",
                      build_receipt="build.json")
        self.assertTrue((self.root / "pre.json").exists())
        self.assertFalse((self.root / "controls-prelaunch.json").exists())
        self.run_args(self.client("mount-write-ok"), gate_only=True, prelaunch_name="pre2.json",
                      observation_name="obs2.json")
        self.assertTrue((self.root / "obs2.json").exists())
        (self.root / "other-build.json").write_text(json.dumps(self.receipt))
        self.assertEqual(self.run_args(self.client(), gate_only=True, prelaunch_name="pre3.json",
                                       build_receipt="other-build.json"), 0)
        for bad in ("../x", "a/b", "", ".hidden"):
            code = self.run_args(self.client(), prelaunch_name=bad)
            self.assertEqual(code.code, "run-name-invalid")


PLANTED = "0x5a5a5a5a"
BUS_LINE = json.dumps({
    "sequence": "1", "guest_cycle": "20", "category": 2, "instruction_address": "0x08000000",
    "opcode": "0x00000000", "address": "0x03000000", "value": PLANTED, "width": 4,
    "access_class": 0, "bus_outcome": 0, "exception_kind": 0})


def attempt_doc(status: str = "GUEST_STOP", reason: str = "no-bios-swi",
                termination: Optional[str] = None, cycles: str = "15",
                instructions: str = "1", sha: Optional[str] = ROM_SHA["arm"],
                refusal: Optional[Dict[str, str]] = None, ran: bool = True,
                frame: Any = ("incomplete", "incomplete"), mask: Optional[int] = None,
                count: int = 0, complete: bool = True, version: int = 16) -> Dict[str, Any]:
    return {
        "status": status, "reason": reason, "termination": termination or reason,
        "refusal": refusal, "fixture": {"id": None, "ran": ran, "rom_sha256": sha},
        "claim": {"machine": "agb", "boot": "direct-start", "bios_provider": "none",
                  "cart": {"kind": "rom-only", "rom_sha256": sha}},
        "time": {"cycles": cycles, "instructions": instructions},
        "phase10": {"profile_version": version,
                    "frame": None if frame is None else {"state": frame[0],
                                                          "reason": frame[1]}},
        "trace": None if mask is None else {
            "mask": str(mask), "count": str(count), "capacity": "64", "complete": complete,
            "emitted": True}}


def canned(doc: Dict[str, Any], *lines: str) -> bytes:
    text = json.dumps(doc).encode("utf-8") + b"\nGBL44-TRACE\n"
    if lines:
        text += ("\n".join(lines) + "\n").encode("utf-8")
    return text + b"\nGBL44-RC 1\n"


def scenario_outputs(kind: str) -> List[bytes]:
    """Canned wrapper outputs for attempts 1..3 of one synthetic scenario."""
    swi = {"arm": ARM_LINE, "thumb": THUMB_LINE}
    if kind in ("arm", "thumb"):
        sha = ROM_SHA[kind]
        cycles = GOOD_CYCLES[kind]
        return [canned(attempt_doc(cycles=cycles, sha=sha)),
                canned(attempt_doc(cycles=cycles, sha=sha, mask=4, count=1), swi[kind]),
                canned(attempt_doc(cycles=cycles, sha=sha, mask=14, count=2), swi[kind],
                       BUS_LINE.replace('"sequence": "1"', '"sequence": "1"'))]
    if kind == "timeout":
        doc = dict(status="TIMEOUT", reason="cycle-budget-exhausted", cycles="1000000",
                   instructions="250000")
        return [canned(attempt_doc(**doc)), canned(attempt_doc(mask=4, count=0, **doc)),
                canned(attempt_doc(mask=14, count=1, **doc), BUS_LINE.replace(
                    '"sequence": "1"', '"sequence": "0"'))]
    if kind == "other":
        doc = dict(reason="unsupported-instruction", cycles="40", instructions="5")
        return [canned(attempt_doc(**doc)), canned(attempt_doc(mask=4, count=0, **doc)),
                canned(attempt_doc(mask=14, count=1, **doc), BUS_LINE.replace(
                    '"sequence": "1"', '"sequence": "0"'))]
    if kind == "refused":
        return [canned(attempt_doc(
            status="REFUSED", reason="rom-refused-by-loader", termination="refused-before-run",
            cycles="0", instructions="0", sha=None, ran=False, frame=None,
            refusal={"code": "rom-too-short", "postcondition": "guest-not-executed"}))]
    if kind in ("missing", "unreadable"):
        status, reason = (("MISSING", "rom-file-not-found") if kind == "missing"
                          else ("HARNESS_FAIL", "rom-open-failed"))
        return [canned(attempt_doc(
            status=status, reason=reason, termination="refused-before-run", cycles="0",
            instructions="0", sha=None, ran=False, frame=None))]
    if kind == "overflow":
        doc = dict(cycles="5000", instructions="900")
        full = dict(reason="trace-output-full", cycles="4000", instructions="700")
        return [canned(attempt_doc(**doc)),
                canned(attempt_doc(mask=4, count=1, **doc), ARM_LINE),
                canned(attempt_doc(mask=14, count=2, complete=False, **full),
                       BUS_LINE.replace('"sequence": "1"', '"sequence": "0"'), BUS_LINE)]
    raise AssertionError(kind)


class AttemptTransport(stub.InProcessTransport):
    """In-process stub transport with optional faults on real-attempt containers only."""

    def __init__(self, state_dir: Path, scenario: str, env: Dict[str, str],
                 fault: str = "") -> None:
        super().__init__(state_dir, scenario, env)
        self.fault = fault

    def call(self, args: Any, timeout: float, stdin_bytes: Any) -> Any:
        items = list(args)
        attempt = any("-attempt-" in part for part in items[1:2] + items[-1:])
        if self.fault == "timeout" and attempt and items[0] == "start":
            stub.handle(items, self.state_dir, self.scenario, self.env)
            raise trace.TraceError("docker-timeout", "a docker call timed out")
        if self.fault == "rm-fails" and items[0] == "rm" and attempt_name(items):
            stub.handle(["inspect", items[-1]], self.state_dir, self.scenario, self.env)
            return 1, b""
        status, out = super().call(args, timeout, stdin_bytes)
        if self.fault == "inspect-rw" and items[0] == "inspect" and status == 0 and \
                "-attempt-" in items[1]:
            doc = json.loads(out.decode("utf-8"))
            doc[0]["HostConfig"]["ReadonlyRootfs"] = False
            out = (json.dumps(doc) + "\n").encode("utf-8")
        return status, out


def attempt_name(items: List[str]) -> bool:
    return "-attempt-" in items[-1]


class RunAttemptsTests(RunBase):
    def prepare(self, kind: str, fault: str = "", scenario: str = "ok",
                outputs: Optional[List[bytes]] = None) -> Any:
        self.write_receipt()
        for index, data in enumerate(outputs or scenario_outputs(kind), 1):
            path = self.outputs / ("attempt-%d.out" % index)
            path.write_bytes(data)
            self.roles["GBL_STUB_OUT_ROLE_ATTEMPT_%d" % index] = str(path)
        env = dict(self.roles)
        self.transport_used = AttemptTransport(self.tmp / ("st-%d" % len(self.log_dirs())),
                                               scenario, env, fault)
        self.transport_used.state_dir.mkdir()
        client = container.DockerClient("docker", transport=self.transport_used)
        self.assertEqual(client.run(["build", "-f", "Dockerfile", "--label",
                                     container.TASK_LABEL, "-t", self.ref, "ctx"])[0], 0)
        return client

    def log_dirs(self) -> List[Path]:
        return list(self.tmp.glob("st-*"))

    def executed(self, kind: str, **over: Any) -> Dict[str, Any]:
        code = self.run_args(self.prepare(kind), **over)
        self.assertEqual(code, 0, self.stderr)
        return self.observation()

    def containers_left(self) -> Dict[str, Any]:
        return json.loads((self.transport_used.state_dir / "state.json").read_text())["containers"]

    def attempt_creates(self) -> List[List[str]]:
        return [a for a in self.creates() if self.role_of(a).startswith("attempt-")]

    def test_arm_swi_run_is_executed_and_validates(self) -> None:
        obs = self.executed("arm")
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=no\n")
        self.assertEqual([a["role"] for a in obs["attempts"]],
                         ["baseline", "exception", "bus-dma-exception"])
        text = self.assert_valid_record(obs)
        self.assertIn("isa=arm opcode=0xef0b0000", text)
        self.assertIn("rom_sha256: omitted", text)
        self.assertEqual(self.containers_left(), {})

    def test_thumb_swi_run_validates(self) -> None:
        obs = self.executed("thumb")
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=no\n")
        self.assertIn("isa=thumb", self.assert_valid_record(obs))

    def test_timeout_run_needs_no_driver(self) -> None:
        obs = self.executed("timeout")
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=no\n")
        self.assertIn("first_stop_kind: none", self.assert_valid_record(obs))

    def test_non_exception_stop_needs_the_driver(self) -> None:
        obs = self.executed("other")
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=yes\n")
        self.assertIn("first_stop_kind: other", self.assert_valid_record(obs))

    def test_overflow_after_a_guest_stop_baseline_needs_the_driver(self) -> None:
        obs = self.executed("overflow")
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=yes\n")
        third = obs["attempts"][2]["observed"]
        self.assertEqual(third["attempt"]["reason"], "trace-output-full")
        self.assertFalse(third["trace"]["complete"])
        self.assertEqual(third["trace"]["records"], 2)
        self.assert_valid_record(obs)

    def test_loader_refusal_ends_after_one_attempt(self) -> None:
        obs = self.executed("refused")
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=no\n")
        self.assertEqual(len(obs["attempts"]), 1)
        self.assertIsNone(obs["attempts"][0]["observed"]["attempt"]["frame_state"])
        self.assertEqual(len(self.attempt_creates()), 1)
        self.assertIn("loader_admission: refused:rom-too-short", self.assert_valid_record(obs))

    def test_open_failures_become_blocked_observations(self) -> None:
        for kind, reason in (("missing", "rom-missing"),
                             ("unreadable", "rom-unreadable-in-container")):
            with self.subTest(kind=kind):
                self.setUp()
                obs = self.executed(kind)
                self.assertEqual(self.stdout, "run-outcome: blocked reason=%s\n" % reason)
                self.assertEqual((obs["outcome"], obs["blocked_reason"]), ("blocked", reason))
                self.assertEqual(obs["attempts"], [])
                self.assertEqual({r["result"] for r in obs["controls"]}, {"pass"})
                self.assert_valid_record(obs)
                self.assertEqual(len(self.attempt_creates()), 1)

    def test_an_unmapped_open_failure_is_a_harness_refusal(self) -> None:
        doc = attempt_doc(status="HARNESS_FAIL", reason="something-else",
                          termination="refused-before-run", sha=None, ran=False, frame=None)
        code = self.run_args(self.prepare("", outputs=[canned(doc)]))
        self.assertEqual(code.code, "attempt-open-failure")
        self.assertEqual(code.exit_code, 2)
        self.assertFalse((self.root / "observation.json").exists())
        self.assertEqual(self.containers_left(), {})

    def test_diverging_attempts_are_refused(self) -> None:
        outputs = scenario_outputs("arm")
        outputs[1] = canned(attempt_doc(cycles="16", mask=4, count=1), ARM_LINE)
        code = self.run_args(self.prepare("", outputs=outputs))
        self.assertEqual(code.code, "attempt-mismatch")
        self.assertFalse((self.root / "observation.json").exists())
        outputs = scenario_outputs("arm")
        outputs[1] = canned(attempt_doc(version=15, mask=4, count=1), ARM_LINE)
        self.setUp()
        code = self.run_args(self.prepare("", outputs=outputs))
        self.assertEqual(code.code, "attempt-profile-mismatch")

    def test_inspect_failure_never_starts_the_container(self) -> None:
        code = self.run_args(self.prepare("arm", fault="inspect-rw"))
        self.assertEqual(code, 0, self.stderr)
        self.assertEqual(self.stdout, "run-outcome: blocked reason=inspect-mismatch\n")
        obs = self.observation()
        self.assertEqual((obs["outcome"], obs["blocked_reason"]), ("blocked", "inspect-mismatch"))
        self.assertEqual({r["result"] for r in obs["controls"]}, {"pass"})
        self.assert_valid_record(obs)
        starts = [e["args"] for e in self.log() if e["args"][0] == "start"]
        self.assertTrue(all("-attempt-" not in " ".join(a) for a in starts))
        self.assertEqual(len(self.attempt_creates()), 1)
        self.assertEqual(self.containers_left(), {})

    def test_a_modified_rom_yields_no_observation_and_exit_three(self) -> None:
        code = self.run_args(self.prepare("arm", scenario="rom-touch"))
        self.assertIsInstance(code, trace.TraceError)
        self.assertEqual((code.code, code.exit_code), ("rom-modified", 3))
        self.assertFalse((self.root / "observation.json").exists())
        for text in (self.stdout, self.stderr):
            self.assertNotIn(self.rom_path, text)

    def test_a_rom_swapped_before_a_create_is_refused_before_any_mount(self) -> None:
        client = self.prepare("arm")
        real = container.run_attempts
        swapped = self.tmp / "swapped.gba"
        swapped.write_bytes(b"x")

        def swap_then_run(*a: Any, **k: Any) -> Any:
            os.unlink(str(self.rom))
            os.symlink(str(swapped), str(self.rom))
            return real(*a, **k)

        with unittest.mock.patch.object(container, "run_attempts", swap_then_run):
            code = self.run_args(client)
        self.assertEqual((code.code, code.exit_code), ("rom-not-authorized", 2))
        self.assertEqual(self.attempt_creates(), [])
        self.assertFalse((self.root / "observation.json").exists())

    def test_a_rom_touched_before_a_create_is_rom_modified_without_a_create(self) -> None:
        client = self.prepare("arm")
        real = container.run_attempts

        def touch_then_run(*a: Any, **k: Any) -> Any:
            os.utime(str(self.rom), (1, 1))
            return real(*a, **k)

        with unittest.mock.patch.object(container, "run_attempts", touch_then_run):
            code = self.run_args(client)
        self.assertEqual((code.code, code.exit_code), ("rom-modified", 3))
        self.assertEqual(self.attempt_creates(), [])

    def test_rom_identity_includes_device_inode_and_mode(self) -> None:
        before = container.stat_rom(self.rom_path)
        self.assertIn("ino", before)
        for key, value in (("ino", before["ino"] + 1), ("dev", before["dev"] + 1),
                           ("mode", before["mode"] ^ 0o1)):
            after = dict(before)
            after[key] = value
            self.assertTrue(container._rom_changed(before, after), key)
        self.assertFalse(container._rom_changed(before, dict(before)))

    def test_a_deleted_rom_after_the_run_counts_as_modified(self) -> None:
        client = self.prepare("arm")
        real = container.run_attempts

        def run_then_delete(*a: Any, **k: Any) -> Any:
            outcome = real(*a, **k)
            os.unlink(str(self.rom))
            return outcome

        with unittest.mock.patch.object(container, "run_attempts", run_then_delete):
            code = self.run_args(client)
        self.assertEqual(code.code, "rom-modified")

    def test_a_start_timeout_kills_and_removes(self) -> None:
        code = self.run_args(self.prepare("arm", fault="timeout"))
        self.assertEqual(code.code, "run-timeout")
        self.assertEqual(code.exit_code, 2)
        names = [e["args"][0] for e in self.log()]
        self.assertIn("kill", names)
        self.assertEqual(self.containers_left(), {})
        self.assertFalse((self.root / "observation.json").exists())

    def test_a_removal_failure_is_reported_without_losing_the_observation(self) -> None:
        code = self.run_args(self.prepare("arm", fault="rm-fails"))
        self.assertEqual(code, 0, self.stderr)
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=no cleanup-pending\n")
        self.assertTrue((self.root / "observation.json").exists())

    def test_summary_line_prints_no_stop_reason_path_or_value(self) -> None:
        self.executed("arm")
        self.assertRegex(self.stdout, r"^run-outcome: executed needs-driver=(yes|no)\n$")
        for text in (self.stdout, self.stderr):
            for word in ("no-bios-swi", self.rom_path, PLANTED, "0xef0b0000", "/rom/in.gba"):
                self.assertNotIn(word, text)

    def test_evidence_files_are_private_and_digested_and_hold_the_values(self) -> None:
        obs = self.executed("arm")
        evidence = self.root / "evidence"
        self.assertEqual(stat.S_IMODE(os.stat(str(evidence)).st_mode), 0o700)
        names = sorted(p.name for p in evidence.glob("*"))
        self.assertEqual(names, ["attempt-1.json", "attempt-1.trace.jsonl", "attempt-2.json",
                                 "attempt-2.trace.jsonl", "attempt-3.json",
                                 "attempt-3.trace.jsonl"])
        import hashlib
        for item in obs["attempts"]:
            stem = "attempt-%d" % item["n"]
            data = (evidence / (stem + ".json")).read_bytes()
            self.assertEqual(item["stdout_sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(stat.S_IMODE(os.stat(str(evidence / (stem + ".json"))).st_mode),
                             0o600)
            tdata = (evidence / (stem + ".trace.jsonl")).read_bytes()
            if item["n"] == 1:
                self.assertIsNone(item["trace_sha256"])
            else:
                self.assertEqual(item["trace_sha256"], hashlib.sha256(tdata).hexdigest())
        self.assertIn(PLANTED, (evidence / "attempt-3.trace.jsonl").read_text())
        self.assertNotIn(PLANTED, json.dumps(obs))
        self.assertEqual(stat.S_IMODE(os.stat(str(self.root / "observation.json")).st_mode),
                         0o600)

    def test_existing_evidence_is_refused_without_a_container(self) -> None:
        client = self.prepare("arm")
        (self.root / "evidence").mkdir()
        code = self.run_args(client)
        self.assertEqual(code.code, "evidence-exists")
        self.assertEqual(self.attempt_creates(), [])
        evidence = self.tmp / "ev2"
        evidence.mkdir()
        (evidence / "attempt-1.json").write_text("x")
        ready = {"image_ref": self.ref, "image_id": self.receipt["task_image_id"],
                 "user": "65534:65534", "rom_path": self.rom_path,
                 "rom_stat": container.stat_rom(self.rom_path)}
        with self.assertRaises(trace.TraceError) as caught:
            container.run_attempts(client, ready, evidence)
        self.assertEqual(caught.exception.code, "evidence-exists")
        self.assertEqual(self.containers_left(), {})

    def test_attempt_arguments_match_the_controls_except_name_and_mount(self) -> None:
        self.executed("arm")
        creates = self.creates()
        controls = [a for a in creates if self.role_of(a) == "controls"][0]
        attempts = self.attempt_creates()
        self.assertEqual([self.role_of(a) for a in attempts],
                         ["attempt-1", "attempt-2", "attempt-3"])

        def head(args: List[str]) -> List[str]:
            masked = mask_args(args)
            return masked[:masked.index(self.ref)]

        for args in attempts:
            self.assertEqual(head(args), head(controls))
            mount = stub.parse_create(args[1:])["mounts"][0]
            self.assertEqual((mount["src"], mount["dst"], mount["readonly"]),
                             (self.rom_path, "/rom/in.gba", True))
        self.assertEqual(self.real_sources(), [self.rom_path] * 3)
        commands = [stub.parse_create(a[1:])["command"] for a in attempts]
        self.assertNotIn("--trace-mask", commands[0])
        self.assertEqual(commands[1][commands[1].index("--trace-mask") + 1:][:4],
                         ["4", "--trace-capacity", "64", "--trace-output"])
        self.assertEqual(commands[2][commands[2].index("--trace-mask") + 1:][:4],
                         ["14", "--trace-capacity", "65536", "--trace-output"])
        for command in commands:
            self.assertEqual(command[command.index("--frames") + 1], "120")

    def test_rom_digest_policy_omit_by_default_and_record_on_request(self) -> None:
        obs = self.executed("arm")
        self.assertEqual(obs["identity"]["rom_sha256_policy"], "omit")
        self.setUp()
        obs = self.executed("arm", record_rom_digest=True)
        self.assertEqual(obs["identity"]["rom_sha256_policy"], "record")
        self.assertIn("rom_sha256: " + ROM_SHA["arm"], self.assert_valid_record(obs))
        self.setUp()
        obs = self.executed("refused", record_rom_digest=True)
        self.assertEqual(obs["identity"]["rom_sha256_policy"], "omit")

    def test_gate_only_then_run_in_one_private_root(self) -> None:
        client = self.prepare("arm")
        self.assertEqual(self.run_args(client, gate_only=True), 0)
        path = self.root / "controls-prelaunch.json"
        before = (path.read_bytes(), os.stat(str(path)).st_mtime_ns)
        self.assertEqual(self.attempt_creates(), [])
        self.assertEqual(self.run_args(client), 0, self.stderr)
        self.assertEqual((path.read_bytes(), os.stat(str(path)).st_mtime_ns), before)
        self.assertEqual(self.stdout, "run-outcome: executed needs-driver=no\n")
        self.assertEqual(len(self.attempt_creates()), 3)

    def command(self, *argv: str) -> Any:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = trace.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_needs_driver_reports_every_class_and_blocked_observations(self) -> None:
        expected = {"arm": "no", "timeout": "no", "other": "yes", "overflow": "yes",
                    "refused": "no"}
        for kind, answer in expected.items():
            self.setUp()
            self.executed(kind)
            code, out, _err = self.command("needs-driver", "--observation",
                                           str(self.root / "observation.json"))
            self.assertEqual((code, out), (0, answer + "\n"), kind)
        self.setUp()
        self.rom.unlink()
        self.write_receipt()
        self.run_args(self.client())
        code, out, _err = self.command("needs-driver", "--observation",
                                       str(self.root / "observation.json"))
        self.assertEqual((code, out), (0, "no\n"))
        self.setUp()
        self.write_receipt()
        self.run_args(self.client("mount-write-ok"))
        code, out, _err = self.command("needs-driver", "--observation",
                                       str(self.root / "observation.json"))
        self.assertEqual((code, out), (0, "no\n"))

    def test_needs_driver_refuses_a_malformed_observation(self) -> None:
        path = self.tmp / "o.json"
        for text in ('{"x": 1}', '{"attempts": [5]}', "[]"):
            path.write_text(text)
            code, _out, err = self.command("needs-driver", "--observation", str(path))
            self.assertEqual(code, 2)
            self.assertIn("observation-malformed", err)

    def test_check_observation_validates_in_memory_and_writes_nothing(self) -> None:
        self.executed("arm")
        path = self.root / "observation.json"
        before = sorted(os.listdir(str(self.root)))
        code, out, _err = self.command("check-observation", "--observation", str(path))
        self.assertEqual((code, out), (0, "check-observation ok\n"))
        self.assertEqual(sorted(os.listdir(str(self.root))), before)
        self.assertEqual(json.loads(path.read_text())["cleanup"], "pending")

    def test_check_observation_refuses_inconsistent_observations(self) -> None:
        self.executed("arm")
        good = json.loads((self.root / "observation.json").read_text())
        bad = self.tmp / "bad.json"
        edits = (lambda d: d["attempts"].pop(),
                 lambda d: d["controls"][3].update(result="fail", observed="ok"),
                 lambda d: d["attempts"][1]["observed"]["attempt"].update(cycles=99),
                 lambda d: d.update(schema="other"))
        for edit in edits:
            doc = json.loads(json.dumps(good))
            edit(doc)
            bad.write_text(json.dumps(doc))
            code, _out, err = self.command("check-observation", "--observation", str(bad))
            self.assertEqual(code, 2)
            self.assertIn("refused:", err)

    def test_malformed_observation_files_refuse_with_a_stable_code(self) -> None:
        self.executed("arm")
        good = json.loads((self.root / "observation.json").read_text())
        good["cleanup"] = "image-removed"
        bad = self.tmp / "malformed.json"
        edits = []
        for key in ("refusal_code", "ran", "machine", "boot", "bios_provider", "cart_kind",
                    "profile_version"):
            edits.append(lambda d, k=key: d["attempts"][0]["observed"]["attempt"].pop(k))
        edits.append(lambda d: d["attempts"][0]["observed"].update(attempt=[1]))
        edits.append(lambda d: d["attempts"][0].update(observed=None))
        edits.append(lambda d: d["attempts"][0].update(n="x"))
        edits.append(lambda d: d.update(controls=[5]))
        edits.append(lambda d: d.update(identity=7))
        for index, edit in enumerate(edits):
            doc = json.loads(json.dumps(good))
            edit(doc)
            bad.write_text(json.dumps(doc))
            for command in ("check-observation", "needs-driver"):
                code, out, err = self.command(command, "--observation", str(bad))
                if command == "needs-driver" and code == 0:
                    continue  # a classifier, not a validator: it may tolerate the shape
                self.assertEqual(code, 2, (index, command, err))
                self.assertTrue(err.startswith("refused: "), (index, command, err))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(self.tmp), err)
            rendered = self.tmp / ("out-%d.md" % index)
            code, _out, err = self.command("render-record", "--observation", str(bad),
                                           "--out", str(rendered))
            self.assertEqual(code, 2, (index, err))
            self.assertNotIn("Traceback", err)
            self.assertFalse(rendered.exists())
        bad.write_text("{")
        code, _out, err = self.command("check-observation", "--observation", str(bad))
        self.assertEqual(code, 2)

    def test_check_observation_cleanup_substitution(self) -> None:
        self.executed("arm")
        doc = json.loads((self.root / "observation.json").read_text())
        self.assertEqual(container.finalize_cleanup(doc)["cleanup"], "image-removed")
        doc["identity"].pop("task_image_id")
        self.assertEqual(container.finalize_cleanup(doc)["cleanup"], "nothing-created")
        doc["cleanup"] = "image-removed"
        self.assertEqual(container.finalize_cleanup(doc)["cleanup"], "image-removed")


def build_entry_layout(tmp: Path) -> Dict[str, Any]:
    """A temporary repository, ROM stand-in, private root, receipt, canned outputs and a host
    runner script, for tests that run the real script entry (no Docker, stub transport only)."""
    repo = make_temp_repo(tmp / "repo")
    commit = commit_files(repo, ["src/a.c", "scripts/golden-sun/Dockerfile"], "init")
    rom_dir = repo / container.ROM_DIR
    rom_dir.mkdir(parents=True)
    rom = rom_dir / container.ROM_FILENAME
    rom.write_bytes(trace.control_rom_bytes("arm-swi"))
    os.chmod(str(rom), 0o644)
    root = tmp / "private-root"
    root.mkdir()
    ref = container.IMAGE_REPO + ":" + commit[:12]
    receipt = {"schema": container.BUILD_SCHEMA, "outcome": "ok", "blocked_reason": "none",
               "build_commit": commit, "base_image_digest": container.BASE_DIGEST,
               "task_image_ref": ref, "task_image_id": stub.image_id(ref)}
    (root / "build.json").write_text(json.dumps(receipt))
    outputs = tmp / "outputs"
    outputs.mkdir()
    env: Dict[str, str] = {}
    files = {"PARITY_ARM": wrapper_output("arm"), "PARITY_THUMB": wrapper_output("thumb"),
             "PARITY_ARM_ROOT": wrapper_output("arm"),
             "PARITY_THUMB_ROOT": wrapper_output("thumb")}
    for index, data in enumerate(scenario_outputs("arm"), 1):
        files["ATTEMPT_%d" % index] = data
    for role, data in files.items():
        (outputs / (role + ".out")).write_bytes(data)
        env["GBL_STUB_OUT_ROLE_" + role] = str(outputs / (role + ".out"))
    host = tmp / "host-runner"
    docs = {isa: [run_doc(isa).decode("utf-8"), trace_bytes(isa).decode("utf-8")]
            for isa in ("arm", "thumb")}
    host.write_text(
        "#!" + sys.executable + "\nimport json, sys\n"
        "docs = json.loads(%r)\n"
        "argv = sys.argv[1:]\n"
        "isa = 'thumb' if 'thumb' in argv[argv.index('--rom') + 1] else 'arm'\n"
        "with open(argv[argv.index('--trace-output') + 1], 'w') as stream:\n"
        "    stream.write(docs[isa][1])\n"
        "sys.stdout.write(docs[isa][0])\n"
        "sys.exit(1)\n" % json.dumps(docs))
    os.chmod(str(host), 0o755)
    state = tmp / "stub-state"
    state.mkdir()
    status, _out = stub.handle(["build", "-f", "Dockerfile", "--label", container.TASK_LABEL,
                                "-t", ref, "ctx"], state, "ok", {})
    assert status == 0
    return {"repo": repo, "rom": rom, "root": root, "env": env, "host": host, "state": state,
            "ref": ref}


def spawn_violations(source: str) -> List[str]:
    """Names of classes that spawn processes outside the two sanctioned smoke tests."""
    found: List[str] = []
    for cls in [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef)]:
        if cls.name == "ControlsProbeBehaviorTests":
            continue
        if cls.name == "StubSmokeTests":
            users = [f.name for f in cls.body if isinstance(f, ast.FunctionDef) and f.name.startswith("test_") and any(
                (isinstance(n, ast.Name) and n.id == "WRAPPER") or
                (isinstance(n, ast.Attribute) and n.attr == "run_wrapper")
                for n in ast.walk(f))]
            if len(users) != 2:
                found.append("StubSmokeTests:%d" % len(users))
            continue
        for node in ast.walk(cls):
            if isinstance(node, ast.Name) and node.id in ("WRAPPER", "subprocess"):
                found.append(cls.name)
                break
    return found


class ControlsProbeBehaviorTests(unittest.TestCase):
    """Runs only the network probe block of controls.sh under sh against a temporary sysfs
    stand-in (no docker, no private input); the one sanctioned spawn besides StubSmokeTests."""
    TEXT = CONTROLS_SH.read_text()

    def test_network_probe_counts_only_live_directory_entries(self) -> None:
        self.assertIn('[ -d "$entry" ] && [ "${entry##*/}" != lo ]', self.TEXT)
        sysfs = tempfile.mkdtemp(prefix="gbl44-net-")
        self.addCleanup(shutil.rmtree, sysfs, True)

        def probe(entries: dict) -> str:
            for name, state in entries.items():
                if state is None:
                    open(os.path.join(sysfs, name), "w").close()
                else:
                    os.makedirs(os.path.join(sysfs, name), exist_ok=True)
                    with open(os.path.join(sysfs, name, "operstate"), "w") as handle:
                        handle.write(state + "\n")
            start = self.TEXT.index("v=denied\nif timeout")
            end = self.TEXT.index("printf 'control network-denied")
            block = self.TEXT[start:end].replace("timeout 3 bash -c 'exec 3<>/dev/tcp/192.0.2.1/80'", "false")
            block = block.replace("/sys/class/net", sysfs)
            out = subprocess.run(["sh", "-c", block + '\necho "$v"'], capture_output=True, text=True, check=True)
            for name in list(entries):
                path = os.path.join(sysfs, name)
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            return out.stdout.strip()

        self.assertEqual(probe({"lo": "unknown", "gre0": "down", "bonding_masters": None}), "denied")
        self.assertEqual(probe({"lo": "unknown", "eth0": "up"}), "ok")
        self.assertEqual(probe({"lo": "unknown", "bonding_masters": None, "eth0": "unknown"}), "ok")
        block = self.TEXT.split("network-denied")[0].split("Denied only when the connect")[1]
        self.assertIn("v=denied", block)
        self.assertIn("then v=ok", block)


class SpawnBudgetTests(unittest.TestCase):
    SOURCE = Path(__file__).read_text()

    def test_real_source_is_within_budget(self) -> None:
        self.assertEqual(spawn_violations(self.SOURCE), [])

    def test_wrapper_name_is_not_spelled_out_here(self) -> None:
        literal = "phase44_docker" + "_stub" + ".sh"
        self.assertEqual(self.SOURCE.count(literal), 0)

    def test_a_third_shell_wrapper_test_is_detected(self) -> None:
        mutated = self.SOURCE.replace(
            "\n    def test_smoke_prune_is_refused_and_logged(self)",
            "\n    def test_smoke_third(self) -> None:\n        self.run_wrapper(self.tmp)\n"
            "        WRAPPER\n\n    def test_smoke_prune_is_refused_and_logged(self)", 1)
        self.assertNotEqual(mutated, self.SOURCE)
        self.assertTrue(spawn_violations(mutated))

    def test_a_bulk_class_using_the_wrapper_is_detected(self) -> None:
        mutated = self.SOURCE + ("\n\nclass BulkTests(unittest.TestCase):\n"
                                 "    def test_bulk(self) -> None:\n        WRAPPER\n")
        self.assertTrue(spawn_violations(mutated))
        mutated = self.SOURCE + ("\n\nclass BulkTests(unittest.TestCase):\n"
                                 "    def test_bulk(self) -> None:\n        subprocess.run([])\n")
        self.assertTrue(spawn_violations(mutated))

    def test_removing_a_smoke_test_is_detected(self) -> None:
        mutated = self.SOURCE.replace("self.run_wrapper(state, \"system\"", "self.skip(state, \"system\"")
        self.assertNotEqual(mutated, self.SOURCE)
        self.assertTrue(spawn_violations(mutated))


class ContainerCompatTests(unittest.TestCase):
    FILES = ("phase44_container.py", "test_phase44_container.py", "phase44_docker_stub.py")

    def pattern(self) -> "re.Pattern[str]":
        parts = [
            r"\." + "remove" + "prefix" + r"\(", r"\." + "remove" + "suffix" + r"\(",
            "math" + r"\." + "pro" + "d", "math" + r"\." + "lc" + "m",
            "functools" + r"\." + "cache" + r"\b", "zone" + "info", "is_relative" + "_to",
            r"\." + "read" + "link" + r"\(", "waitstatus" + "_to_exitcode", "rand" + "bytes",
            "itertools" + r"\." + "pair" + "wise", "datetime" + r"\." + "U" + "TC",
            "str" + "ict=", r"\b(li" + "st|dic" + "t|tup" + "le|s" + "et|frozen" + "set|ty" + "pe)" + r"\[",
            r"\} *\| *\{", r"\|= *\{", r"^ *ma" + "tch +.*:$",
        ]
        return re.compile("|".join(parts))

    def test_future_annotations_once(self) -> None:
        for name in self.FILES:
            lines = (HERE / name).read_text().splitlines()
            self.assertEqual(sum(1 for l in lines if l == "from __future__ import annotations"),
                             1, name)

    def test_no_python39_api_outside_comments(self) -> None:
        pattern = self.pattern()
        for name in self.FILES:
            for number, line in enumerate((HERE / name).read_text().splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                self.assertIsNone(pattern.search(line), "%s:%d" % (name, number))

    def test_scan_pattern_detects_a_planted_api(self) -> None:
        planted = "x = y." + "remove" + "prefix(" + "'a')"
        self.assertIsNotNone(self.pattern().search(planted))
        self.assertIsNotNone(self.pattern().search("x: " + "li" + "st[str] = []"))


if __name__ == "__main__":
    unittest.main()
