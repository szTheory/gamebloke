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
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

import phase44_container as container
import phase44_docker_stub as stub
import phase44_trace as trace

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


def spawn_violations(source: str) -> List[str]:
    """Names of classes that spawn processes outside the two sanctioned smoke tests."""
    found: List[str] = []
    for cls in [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef)]:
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
