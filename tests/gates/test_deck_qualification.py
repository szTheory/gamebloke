"""Hermetic tests for the Phase 72 Deck qualification kit.

Every case uses temporary directories and stub commands. The suite needs no
build tree, no runner, no fixture, no Docker, and no network. The one stub
launch binds loopback ports, records the Remote RetroPad packets, and exits;
no real RetroArch is started.

The pinned constants are asserted against their tracked sources: the fixture
digest against the Phase 70 proof gate and the video/PCM digests against
``tests/gates/homebrew_rkanoid.cmake``. The embedded agb-hle binding is
asserted against ``profiles/agb-hle.json``.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import zlib
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "deck-qualification.py"
GATES = ROOT / "tests" / "gates"

PINNED_VIDEO = (
    "d019495a08497d0bd61e6b510b09a9b7558bb4e80641e8bcc740717df8cf78ac")
PINNED_PCM = (
    "9bb2b6bbcd4f1973592a2dc602fa9da25af47645f2f8370df8ed160cb3ec8852")
PINNED_FIXTURE = (
    "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48")
# The canonical workload id the tracked contracts/workload-manifest.txt
# recomputes. Pinned so an accidental manifest edit fails this gate.
EXPECTED_WORKLOAD_ID = (
    "835f365547a9332eb96bc79e40c606549918a81febbb150aef7cd44438448380")

# A measured, idle host block for the stub deck runs. The public keys match the
# kit's HOST_RECORD_FIELDS; the private raw keys feed idle_verdict.
FAST_HOST: Dict[str, Any] = {
    "psi_cpu_some_avg10": "1.00",
    "load_norm_min": "0.100",
    "load_norm_median": "0.200",
    "load_norm_max": "0.300",
    "load_norm_spread": "0.200",
    "scaling_governor": "schedutil",
    "scaling_cur_freq_mhz": "1600",
    "power_profile": "balanced",
    "_psi_raw": 1.0,
    "_load_max_raw": 0.300,
}


def fast_host_condition(*_args: Any, **_kwargs: Any) -> Dict[str, Any]:
    """A deterministic measured host block so stub launches do not sleep."""
    return dict(FAST_HOST)


def load_gate():
    spec = importlib.util.spec_from_file_location("deck_qualification", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = load_gate()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Patched:
    def __init__(self, **values: Any):
        self.values = values
        self.old: Dict[str, Any] = {}

    def __enter__(self) -> "Patched":
        for key, value in self.values.items():
            self.old[key] = getattr(gate, key)
            setattr(gate, key, value)
        return self

    def __exit__(self, *exc: Any) -> None:
        for key, value in self.old.items():
            setattr(gate, key, value)


def run_gate(argv: List[str],
             cwd: Optional[Path] = None) -> Tuple[int, str, str]:
    gate._SUMMARY_EMITTED = False
    gate._ACTIVE_PROCESS = None
    gate._ACTIVE_PGID = None
    out, err = io.StringIO(), io.StringIO()
    code = 0
    old_cwd = os.getcwd()
    try:
        if cwd is not None:
            os.chdir(cwd)
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = gate.main(argv)
            except SystemExit as exc:
                code = int(exc.code or 0)
    finally:
        os.chdir(old_cwd)
        gate._ACTIVE_PROCESS = None
        gate._ACTIVE_PGID = None
    return code, out.getvalue(), err.getvalue()


def write_stub_runner(directory: Path, fixture_sha: str,
                      video_sha: str = PINNED_VIDEO,
                      pcm_sha: str = PINNED_PCM,
                      sleep: float = 0.0,
                      marker: Optional[Path] = None,
                      status: str = "TIMEOUT",
                      reason: str = "cycle-budget") -> Path:
    marker_code = ""
    if marker is not None:
        marker_code = "open(%r, 'w').write('launched')\n" % str(marker)
    document = {
        "schema": "gamebloke.result/1",
        "status": status,
        "reason": reason,
        "fixture": {"ran": True, "rom_sha256": fixture_sha},
        "phase10": {"frame": {"state": "valid"}, "profile_version": 16},
        "raw_video": {"emitted": True, "sha256": video_sha},
        "audio": {"artifact": {"state": "emitted", "sha256": pcm_sha}},
        "semantic": {"state": "absent", "case_id": "0"},
        "time": {"cycles": "5617920", "instructions": "1", "bus_cycles": "1",
                 "internal_cycles": "1", "wait_cycles": "1"},
        "claim": {"bios_provider": "none"},
    }
    script = directory / "stub-runner.py"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import sys, time\n"
        "time.sleep(%r)\n" % sleep +
        marker_code +
        "sys.stdout.write(%r)\n" % json.dumps(document) +
        "sys.stdout.flush()\n")
    script.chmod(0o755)
    return script


def write_profile(directory: Path, **overrides: Any) -> Path:
    data: Dict[str, Any] = {
        "schema": "gamebloke.profile/1",
        "profile_version": 16,
        "id": "agb",
        "bios_provider": "none",
        "hle": {"services": []},
    }
    data.update(overrides)
    path = directory / "profile.json"
    path.write_text(json.dumps(data))
    return path


def write_build_dir(directory: Path, omit: Optional[str] = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    compiler = shutil.which("cc") or sys.executable
    lines = [
        "CMAKE_BUILD_TYPE:STRING=Release",
        "CMAKE_C_FLAGS:STRING=-O2",
        "CMAKE_C_FLAGS_RELEASE:STRING=-O3 -DNDEBUG",
        "CMAKE_C_COMPILER:FILEPATH=%s" % compiler,
    ]
    if omit is not None:
        lines = [line for line in lines if not line.startswith(omit + ":")]
    (directory / "CMakeCache.txt").write_text("\n".join(lines) + "\n")
    return directory


def self_check_argv(tmp: Path, runner: Path, build: Path, fixture: Path,
                    profile: Path, work: Path,
                    time_bound: int = 180) -> List[str]:
    return ["self-check", "--runner", str(runner), "--build-dir", str(build),
            "--fixture", str(fixture), "--profile", str(profile),
            "--work", str(work), "--time-bound", str(time_bound)]


STUB_CORE_SOURCE = """
#include <stdbool.h>
struct retro_system_info {
  const char *library_name;
  const char *library_version;
  const char *valid_extensions;
  bool need_fullpath;
  bool block_extract;
};
void retro_get_system_info(struct retro_system_info *info) {
  info->library_name = "Gamebloke";
  info->library_version = "%s";
  info->valid_extensions = "gba";
  info->need_fullpath = true;
  info->block_extract = false;
}
"""


def build_stub_core(path: Path, version: Optional[str] = None) -> Path:
    """Compile a minimal libretro module so the version reader path is real.

    The default version is the manifest's source-only build id. A real core's
    ``library_version`` is compiler-specific, so the record boundary binds only
    the embedded source revision; this stub exercises the reader and the
    compiler-suffix controls.
    """
    if version is None:
        version = gate.manifest_values()["build_id"]
    source = path.with_suffix(".c")
    source.write_text(STUB_CORE_SOURCE % version)
    cc = os.environ.get("CC", "cc")
    flags = ["-shared", "-fPIC"]
    if sys.platform == "darwin":
        flags = ["-dynamiclib", "-fPIC"]
    subprocess.run([cc] + flags + ["-o", str(path), str(source)], check=True)
    source.unlink()
    return path


def make_package(tmp: Path,
                 core_version: Optional[str] = None,
                 ) -> Tuple[Path, Path, Path, str, str]:
    """Create a package-like directory and return its paths and digests."""
    package = tmp / "package"
    package.mkdir()
    shutil.copyfile(SCRIPT, package / "deck-qualification.py")
    shutil.copyfile(ROOT / "contracts" / "workload-manifest.txt",
                    package / "workload-manifest.txt")
    core = package / "gamebloke_libretro.so"
    build_stub_core(core, core_version)
    fixture = package / "rkanoid-fast-smoke.gba"
    fixture.write_bytes(b"stub fixture bytes")
    shutil.copyfile(ROOT / "tests" / "fixtures" / "rkanoid-homebrew-NOTICE.md",
                    package / "rkanoid-fast-smoke-NOTICE.md")
    shutil.copyfile(ROOT / "tests" / "fixtures" / "rkanoid-MIT-LICENSE.txt",
                    package / "rkanoid-fast-smoke-LICENSE.txt")
    names = [
        "deck-qualification.py",
        "workload-manifest.txt",
        "gamebloke_libretro.so",
        "rkanoid-fast-smoke.gba",
        "rkanoid-fast-smoke-NOTICE.md",
        "rkanoid-fast-smoke-LICENSE.txt",
    ]
    entries = ["%s  %s" % (sha256_file(package / name), name)
               for name in names]
    (package / "SHA256SUMS").write_text("\n".join(entries) + "\n")
    fixture_sha = sha256_file(fixture)
    core_sha = sha256_file(core)
    return package, core, fixture, fixture_sha, core_sha


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def deck_session_line(fixture_sha256: str,
                      run_nonce: str = "__RUN_NONCE__") -> str:
    """The exact session shape a deck run reports for the pinned workload.

    ``run_nonce`` defaults to a placeholder the launch stub replaces with the
    kit-generated nonce from GAMEBLOKE_RUN_NONCE at run time.
    """
    return telemetry_line(
        "session", frames=1200, wall_ns=20_000_000_000,
        input_timeline_sha256=gate.EXPECTED_INPUT_TIMELINE_SHA256,
        qualification="canonical-v1",
        build_id=gate.manifest_values()["build_id"],
        rom_sha256=fixture_sha256, run_nonce=run_nonce)


_UNSET = object()


def _telemetry_text(value: Any) -> str:
    return "null" if value is None else str(value)


def telemetry_line(kind: str, frames: int = 600,
                   wall_ns: int = 10_000_000_000,
                   fps_milli: Optional[int] = None,
                   audio_status: str = "available",
                   underrun: Optional[int] = 0,
                   occupancy: Optional[int] = 87,
                   offered: int = 1000,
                   accepted: int = 1000,
                   dropped: int = 0,
                   window_cycles: Optional[int] = None,
                   input_timeline_sha256: Optional[str] = None,
                   qualification: str = "off",
                   build_id: Any = _UNSET,
                   rom_sha256: Any = _UNSET,
                   hle_mask: Any = _UNSET,
                   run_nonce: Any = _UNSET,
                   guest_cycles: Any = _UNSET,
                   guest_instructions: Any = _UNSET,
                   semantic_digest: Any = _UNSET) -> str:
    if fps_milli is None:
        fps_milli = frames * 1000000 // max(1, wall_ns // 1000000)
    if window_cycles is None:
        window_cycles = frames * gate.FRAME_CYCLES
    if input_timeline_sha256 is None:
        input_timeline_sha256 = "null"
    if build_id is _UNSET:
        build_id = "0.3.0+test"
    if rom_sha256 is _UNSET:
        rom_sha256 = "a" * 64
    if hle_mask is _UNSET:
        hle_mask = 32767
    if run_nonce is _UNSET:
        run_nonce = "0123456789abcdef0123456789abcdef"
    if guest_cycles is _UNSET:
        guest_cycles = frames * gate.FRAME_CYCLES
    if guest_instructions is _UNSET:
        guest_instructions = (max(1, guest_cycles // 2)
                              if isinstance(guest_cycles, int) else None)
    if semantic_digest is _UNSET:
        semantic_digest = "b" * 64
    underrun_text = "null" if underrun is None else str(underrun)
    occupancy_text = "null" if occupancy is None else str(occupancy)
    shortfall = max(0, offered - accepted)
    if kind == "session":
        head = ("session_frames=%d session_wall_ns=%d" % (frames, wall_ns))
        extra = ("input_timeline_sha256=%s qualification=%s "
                 "build_id=%s rom_sha256=%s hle_mask=%s run_nonce=%s "
                 "guest_cycles=%s guest_instructions=%s semantic_digest=%s " %
                 (input_timeline_sha256, qualification,
                  _telemetry_text(build_id), _telemetry_text(rom_sha256),
                  _telemetry_text(hle_mask), _telemetry_text(run_nonce),
                  _telemetry_text(guest_cycles),
                  _telemetry_text(guest_instructions),
                  _telemetry_text(semantic_digest)))
    else:
        head = ("window_frames=%d window_cycles=%d window_wall_ns=%d" %
                (frames, window_cycles, wall_ns))
        extra = ""
    return ("Gamebloke telemetry schema=2 kind=%s %s "
            "run_mean_ns=%d fps_milli=%d %s"
            "audio_sink=batch "
            "audio_offered=%d audio_accepted=%d audio_shortfall=%d "
            "audio_dropped=%d audio_status=%s "
            "audio_underrun_likely=%s audio_occupancy_min=%s" %
            (kind, head, max(1, wall_ns // frames), fps_milli, extra,
             offered, accepted, shortfall, dropped, audio_status,
             underrun_text, occupancy_text))


def summary_values(out: str) -> Dict[str, str]:
    """Return the key/value pairs of the one summary block in ``out``."""
    lines = out.splitlines()
    start = lines.index(gate.SUMMARY_HEADER)
    end = lines.index(gate.SUMMARY_FOOTER)
    return {line.split(": ", 1)[0]: line.split(": ", 1)[1]
            for line in lines[start + 1:end] if ": " in line}


def status_reply(fixture: Path, status: str = "PLAYING",
                 system_id: str = "game_boy_advance",
                 crc: Optional[str] = None,
                 basename: Optional[str] = None) -> str:
    """The exact GET_STATUS reply RetroArch 1.22.2 sends for this content."""
    if crc is None:
        crc = "%08x" % (zlib.crc32(fixture.read_bytes()) & 0xffffffff)
    if basename is None:
        basename = fixture.name
    return "GET_STATUS %s %s,%s,crc32=%s\n" % (
        status, system_id, basename, crc)


def write_log(path: Path, session: Optional[str] = None,
              window: Optional[str] = None,
              core: str = '[Core] Version: "0.3.0+test"',
              retroarch: str = "[INFO] Version: 1.19.0") -> Path:
    lines = [core, retroarch]
    if window is None:
        window = telemetry_line("window")
    lines.append(window)
    if session is not None:
        lines.append(session)
    path.write_text("\n".join(lines) + "\n")
    return path


class ConstantsTest(unittest.TestCase):
    def test_fixture_matches_phase70_proof(self) -> None:
        sys.path.insert(0, str(GATES))
        try:
            import phase70_proof
        finally:
            sys.path.pop(0)
        self.assertEqual(gate.PINNED_FIXTURE_SHA256,
                         phase70_proof.PINNED_FIXTURE_SHA256[
                             "rkanoid-fast-smoke"])

    def test_video_and_pcm_match_homebrew_gate(self) -> None:
        text = (GATES / "homebrew_rkanoid.cmake").read_text()
        self.assertIn(gate.EXPECTED_VIDEO_SHA256, text)
        self.assertIn(gate.EXPECTED_PCM_SHA256, text)
        self.assertIn("set(phase70_audio_cycles %d)" %
                      gate.EXPECTED_AUDIO_CYCLES, text)

    def test_embedded_binding_matches_tracked_profile(self) -> None:
        profile = json.loads((ROOT / "profiles" / "agb-hle.json").read_text())
        self.assertEqual(gate.EXPECTED_PROFILE_ID, profile["id"])
        self.assertEqual(gate.EXPECTED_PROFILE_VERSION,
                         profile["profile_version"])
        self.assertEqual(gate.EXPECTED_BIOS_PROVIDER,
                         profile["bios_provider"])
        self.assertEqual(list(gate.EXPECTED_HLE_SERVICES),
                         profile["hle"]["services"])

    def test_hle_service_bits_match_tracked_header(self) -> None:
        header = (ROOT / "include" / "gamebloke" / "gamebloke.h").read_text()
        for name, bit in gate.HLE_SERVICE_BITS:
            macro = "GBL_HLE_SERVICE_%s (UINT32_C(1) << %d)" % (
                name.upper(), bit)
            self.assertIn(macro, header)
        self.assertEqual(len(gate.HLE_SERVICE_BITS),
                         len(gate.EXPECTED_HLE_SERVICES))
        self.assertEqual([name for name, _ in gate.HLE_SERVICE_BITS],
                         list(gate.EXPECTED_HLE_SERVICES))
        self.assertEqual(gate.expected_hle_mask(), 32767)

    def test_tracked_manifest_matches_embedded_binding(self) -> None:
        values = gate.manifest_values()
        self.assertEqual(values["fixture_id"], gate.PINNED_FIXTURE_ID)
        self.assertEqual(values["fixture_sha256"],
                         gate.PINNED_FIXTURE_SHA256)
        self.assertEqual(values["profile"], gate.EXPECTED_PROFILE)
        self.assertEqual(values["hle_services"],
                         ",".join(gate.EXPECTED_HLE_SERVICES))
        self.assertEqual(values["hle_mask"], str(gate.expected_hle_mask()))
        self.assertEqual(values["schedule"], gate.EXPECTED_SCHEDULE)
        self.assertEqual(values["input_timeline_sha256"],
                         gate.EXPECTED_INPUT_TIMELINE_SHA256)
        self.assertEqual(values["frame_cycles"], str(gate.FRAME_CYCLES))
        self.assertRegex(values["build_id"], r"^0\.3\.0\+g[0-9a-f]+\.s[0-9a-f]+$")

    def test_summary_field_order_is_unique(self) -> None:
        self.assertEqual(len(gate.DECK_SUMMARY_FIELDS),
                         len(set(gate.DECK_SUMMARY_FIELDS)))


class RecipeContractTest(unittest.TestCase):
    def test_tracked_recipe_is_valid(self) -> None:
        values = gate.verify_recipe(
            ROOT / "contracts" / "build-recipe.txt", ROOT)
        self.assertEqual(values["recipe_domain"], gate.RECIPE_DOMAIN)
        self.assertEqual(values["source_state"], "clean")
        self.assertEqual(values["dirty_diff_sha256"], "null")
        self.assertEqual(values["rebuild_command"], gate.REBUILD_COMMAND)
        self.assertRegex(values["build_id"],
                         r"^[^+]+\+g[0-9a-f]{12}\.s[0-9a-f]{12}$")
        self.assertRegex(values["image_index_digest"],
                         r"^sha256:[0-9a-f]{64}$")

    def test_verify_recipe_refuses_a_changed_build_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "build-recipe.txt"
            lines = []
            for line in (ROOT / "contracts" / "build-recipe.txt").read_text(
            ).splitlines():
                if line.startswith("build_id="):
                    lines.append(
                        "build_id=0.3.0+g000000000000.s0123456789ab")
                else:
                    lines.append(line)
            path.write_text("\n".join(lines) + "\n")
            with self.assertRaises(gate.KitError) as caught:
                gate.verify_recipe(path, ROOT)
        self.assertEqual(caught.exception.code, "recipe-build-id-stale")


class SelfCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-self-check-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _fixture(self) -> Tuple[Path, str]:
        fixture = self.tmp / "fixture.bin"
        fixture.write_bytes(b"fixture bytes")
        return fixture, sha256_file(fixture)

    def _inputs(self, **stub: Any) -> Dict[str, Any]:
        fixture, fixture_sha = self._fixture()
        runner = write_stub_runner(self.tmp, fixture_sha, **stub)
        profile = write_profile(self.tmp)
        build = write_build_dir(self.tmp / "build")
        work = self.tmp / "work"
        return {"fixture": fixture, "fixture_sha": fixture_sha,
                "runner": runner, "profile": profile, "build": build,
                "work": work}

    def test_pass_prints_one_summary(self) -> None:
        inputs = self._inputs(marker=self.tmp / "launched")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = run_gate(self_check_argv(
                self.tmp, inputs["runner"], inputs["build"],
                inputs["fixture"], inputs["profile"], inputs["work"]))
        self.assertEqual(code, 0, err)
        self.assertEqual(out.count(gate.SUMMARY_HEADER), 1)
        self.assertIn("result: PASS", out)
        self.assertIn("expected_output_matched: true", out)
        self.assertTrue((self.tmp / "launched").exists())
        partial = json.loads((inputs["work"] / "self-check.json").read_text())
        self.assertEqual(partial["result"], "pass")

    def test_fixture_digest_mismatch_refuses_before_launch(self) -> None:
        inputs = self._inputs(marker=self.tmp / "launched")
        with Patched(PINNED_FIXTURE_SHA256="0" * 64):
            code, out, err = run_gate(self_check_argv(
                self.tmp, inputs["runner"], inputs["build"],
                inputs["fixture"], inputs["profile"], inputs["work"]))
        self.assertEqual(code, 2)
        self.assertIn("result: REFUSED", out)
        self.assertIn("reason: fixture-digest-mismatch", out)
        self.assertFalse((self.tmp / "launched").exists())
        self.assertIn("fixture-digest-mismatch", err)

    def test_expected_output_mismatch_refuses_after_launch(self) -> None:
        inputs = self._inputs(marker=self.tmp / "launched",
                              video_sha="1" * 64)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = run_gate(self_check_argv(
                self.tmp, inputs["runner"], inputs["build"],
                inputs["fixture"], inputs["profile"], inputs["work"]))
        self.assertEqual(code, 2)
        self.assertIn("result: REFUSED", out)
        self.assertIn("reason: expected-output-mismatch", out)
        self.assertTrue((self.tmp / "launched").exists())

    def test_directory_runner_refused(self) -> None:
        inputs = self._inputs()
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = run_gate(self_check_argv(
                self.tmp, self.tmp, inputs["build"], inputs["fixture"],
                inputs["profile"], inputs["work"]))
        self.assertEqual(code, 2)
        self.assertIn("reason: runner-not-regular", out)

    def test_symlink_runner_refused(self) -> None:
        inputs = self._inputs()
        link = self.tmp / "runner-link"
        link.symlink_to(inputs["runner"])
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = run_gate(self_check_argv(
                self.tmp, link, inputs["build"], inputs["fixture"],
                inputs["profile"], inputs["work"]))
        self.assertEqual(code, 2)
        self.assertIn("reason: runner-symlink", out)

    def test_missing_runner_refused(self) -> None:
        inputs = self._inputs()
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = run_gate(self_check_argv(
                self.tmp, self.tmp / "absent", inputs["build"],
                inputs["fixture"], inputs["profile"], inputs["work"]))
        self.assertEqual(code, 2)
        self.assertIn("reason: runner-missing", out)

    def test_profile_missing_field_refused(self) -> None:
        inputs = self._inputs()
        profile = write_profile(self.tmp, id="")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = run_gate(self_check_argv(
                self.tmp, inputs["runner"], inputs["build"],
                inputs["fixture"], profile, inputs["work"]))
        self.assertEqual(code, 2)
        self.assertIn("reason: profile-malformed", out)

    def test_relative_profile_resolves_against_repository(self) -> None:
        inputs = self._inputs()
        elsewhere = self.tmp / "elsewhere"
        (elsewhere / "profiles").mkdir(parents=True)
        (elsewhere / "profiles" / "agb.json").write_text(json.dumps({
            "schema": "gamebloke.profile/1", "profile_version": 99,
            "id": "evil", "bios_provider": "none", "hle": {"services": []}}))
        repo_profile = ROOT / "profiles" / "agb.json"
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = run_gate(self_check_argv(
                self.tmp, inputs["runner"], inputs["build"],
                inputs["fixture"], Path("profiles/agb.json"),
                inputs["work"]), cwd=elsewhere)
        self.assertEqual(code, 0, err)
        self.assertIn("profile_id: agb", out)
        self.assertIn("profile_version: 16", out)
        self.assertIn("profile_sha256: %s" % sha256_file(repo_profile), out)

    def test_build_missing_flags_refused(self) -> None:
        inputs = self._inputs()
        build = write_build_dir(self.tmp / "build-bad",
                                omit="CMAKE_C_FLAGS_RELEASE")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = run_gate(self_check_argv(
                self.tmp, inputs["runner"], build, inputs["fixture"],
                inputs["profile"], inputs["work"]))
        self.assertEqual(code, 2)
        self.assertIn("reason: build-missing", out)

    def test_time_bound_bounds_the_runner(self) -> None:
        # The self-check deadline starts at entry, so setup (digests and two
        # compiler invocations) can consume part of a short bound on a loaded
        # host. Either bounded-time refusal is correct; the stub must never
        # run to completion.
        inputs = self._inputs(sleep=10.0)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = run_gate(self_check_argv(
                self.tmp, inputs["runner"], inputs["build"],
                inputs["fixture"], inputs["profile"], inputs["work"],
                time_bound=3))
        self.assertEqual(code, 2)
        reasons = ("expected-output-timeout", "time-bound-exceeded")
        self.assertTrue(any("reason: %s" % reason in out for reason in reasons),
                        out)
        self.assertTrue(any(reason in err for reason in reasons), err)

    def test_interrupted_prints_incomplete(self) -> None:
        inputs = self._inputs(sleep=3.0)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            def interrupt() -> None:
                time.sleep(0.8)
                os.kill(os.getpid(), signal.SIGTERM)

            thread = threading.Thread(target=interrupt, daemon=True)
            thread.start()
            code, out, _err = run_gate(self_check_argv(
                self.tmp, inputs["runner"], inputs["build"],
                inputs["fixture"], inputs["profile"], inputs["work"]))
            thread.join(timeout=5.0)
        self.assertNotEqual(code, 0)
        self.assertEqual(out.count(gate.SUMMARY_HEADER), 1)
        self.assertIn("result: INCOMPLETE", out)
        partial = json.loads((inputs["work"] / "self-check.json").read_text())
        self.assertEqual(partial["result"], "incomplete")

    def test_import_needs_no_repository_module(self) -> None:
        package = self.tmp / "alone"
        package.mkdir()
        shutil.copyfile(SCRIPT, package / "deck-qualification.py")
        program = (
            "import importlib.util, sys\n"
            "spec = importlib.util.spec_from_file_location("
            "'deck_qualification', 'deck-qualification.py')\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(module)\n"
            "bad = [name for name in sys.modules if name in "
            "('phase70_proof', 'phase70_measure', 'phase35_benchmark', "
            "'phase60_measure')]\n"
            "print('BAD' if bad else 'OK')\n")
        completed = subprocess.run(
            [sys.executable, "-B", "-c", program], cwd=str(package),
            capture_output=True, text=True, check=False,
            env={"PATH": os.environ.get("PATH", "")})
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "OK")


class PackageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-package-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _core_fixture(self) -> Tuple[Path, Path, str]:
        core = self.tmp / "gamebloke_libretro.so"
        core.write_bytes(b"core bytes")
        fixture = self.tmp / "fixture.bin"
        fixture.write_bytes(b"fixture bytes")
        return core, fixture, sha256_file(fixture)

    def test_package_allowlist_and_sums(self) -> None:
        core, fixture, fixture_sha = self._core_fixture()
        out = self.tmp / "out"
        with Patched(PINNED_FIXTURE_SHA256=fixture_sha):
            code, out_text, err = run_gate(
                ["package", "--core", str(core), "--fixture", str(fixture),
                 "--out", str(out)])
        self.assertEqual(code, 0, err)
        names = sorted(entry.name for entry in out.iterdir())
        self.assertEqual(names, sorted([
            "deck-qualification.py",
            "workload-manifest.txt",
            "gamebloke_libretro.so",
            "rkanoid-fast-smoke.gba",
            "rkanoid-fast-smoke-NOTICE.md",
            "rkanoid-fast-smoke-LICENSE.txt",
            "SHA256SUMS",
        ]))
        lines = (out / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(lines), 6)
        for line in lines:
            digest, name = line.split("  ", 1)
            self.assertEqual(digest, sha256_file(out / name))

    def test_package_carries_and_reads_the_manifest(self) -> None:
        core, fixture, fixture_sha = self._core_fixture()
        out = self.tmp / "out"
        with Patched(PINNED_FIXTURE_SHA256=fixture_sha):
            code, _out_text, err = run_gate(
                ["package", "--core", str(core), "--fixture", str(fixture),
                 "--out", str(out)])
        self.assertEqual(code, 0, err)
        self.assertTrue((out / "workload-manifest.txt").is_file())
        sums = gate.read_sha256sums(out / "SHA256SUMS")
        self.assertIn("workload-manifest.txt", sums)
        self.assertEqual(sums["workload-manifest.txt"],
                         sha256_file(out / "workload-manifest.txt"))
        # The packaged kit resolves the manifest beside itself and computes the
        # same identity as the repository path.
        with Patched(KIT_PATH=out / "deck-qualification.py"):
            self.assertEqual(gate.workload_identity(), EXPECTED_WORKLOAD_ID)

    def test_package_changed_manifest_refused_or_changes_id(self) -> None:
        core, fixture, fixture_sha = self._core_fixture()
        out = self.tmp / "out"
        with Patched(PINNED_FIXTURE_SHA256=fixture_sha):
            code, _out_text, err = run_gate(
                ["package", "--core", str(core), "--fixture", str(fixture),
                 "--out", str(out)])
        self.assertEqual(code, 0, err)
        manifest = out / "workload-manifest.txt"
        manifest.write_text(manifest.read_text().replace(
            "frame_cycles=280896", "frame_cycles=280897"))
        with self.assertRaises(gate.KitError) as caught:
            gate.package_digests(out)
        self.assertEqual(caught.exception.code, "package-digest-mismatch")
        with Patched(KIT_PATH=out / "deck-qualification.py"):
            self.assertNotEqual(gate.workload_identity(), EXPECTED_WORKLOAD_ID)

    def test_package_refuses_digest_mismatch(self) -> None:
        core, fixture, _fixture_sha = self._core_fixture()
        out = self.tmp / "out"
        code, _out, err = run_gate(
            ["package", "--core", str(core), "--fixture", str(fixture),
             "--out", str(out)])
        self.assertEqual(code, 2)
        self.assertIn("fixture-digest-mismatch", err)

    def test_package_digests_refuses_symlinked_entry(self) -> None:
        package, core, _fixture, _fixture_sha, _core_sha = make_package(
            self.tmp)
        external = self.tmp / "external.so"
        shutil.copyfile(core, external)
        entry = package / "gamebloke_libretro.so"
        entry.unlink()
        entry.symlink_to(external)
        # SHA256SUMS still covers the target's bytes; the link itself is the
        # refused input.
        with self.assertRaises(gate.KitError) as caught:
            gate.package_digests(package)
        self.assertEqual(caught.exception.code, "package-entry-symlink")

    def test_package_refuses_private_path(self) -> None:
        private = self.tmp / "private"
        private.mkdir()
        fixture = private / "fixture.bin"
        fixture.write_bytes(b"fixture bytes")
        core, _fixture, _fixture_sha = self._core_fixture()
        code, _out, err = run_gate(
            ["package", "--core", str(core), "--fixture", str(fixture),
             "--out", str(self.tmp / "out")])
        self.assertEqual(code, 2)
        self.assertIn("private-path", err)

    def test_package_refuses_directory_core(self) -> None:
        _core, fixture, fixture_sha = self._core_fixture()
        with Patched(PINNED_FIXTURE_SHA256=fixture_sha):
            code, _out, err = run_gate(
                ["package", "--core", str(self.tmp), "--fixture", str(fixture),
                 "--out", str(self.tmp / "out")])
        self.assertEqual(code, 2)
        self.assertIn("core-not-regular", err)

    def test_package_refuses_nonempty_output(self) -> None:
        core, fixture, fixture_sha = self._core_fixture()
        out = self.tmp / "out"
        out.mkdir()
        (out / "keep").write_text("x")
        with Patched(PINNED_FIXTURE_SHA256=fixture_sha):
            code, _out, err = run_gate(
                ["package", "--core", str(core), "--fixture", str(fixture),
                 "--out", str(out)])
        self.assertEqual(code, 2)
        self.assertIn("output-not-empty", err)


class AtomicWriteTest(unittest.TestCase):
    def test_stale_temp_file_is_a_stable_refusal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "out.json"
            stale = target.with_name(target.name + ".tmp-%d" % os.getpid())
            stale.write_text("stale")
            with self.assertRaises(gate.KitError) as caught:
                gate.atomic_write_bytes(target, b"data")
        self.assertEqual(caught.exception.code, "output-unwritable")


class BuildCoreTest(unittest.TestCase):
    def test_tmp_output_is_not_a_private_path(self) -> None:
        parent = Path(tempfile.mkdtemp(prefix="deck-build-core-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        out = parent / "core"
        with unittest.mock.patch("shutil.which", return_value=None):
            code, _out, err = run_gate(["build-core", "--out", str(out)])
        self.assertEqual(code, 2)
        self.assertIn("docker-missing", err)
        self.assertNotIn("private-path", err)


class PrivatePathTest(unittest.TestCase):
    def test_symlinked_parent_into_private_refused(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="deck-private-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        target = root / "private"
        target.mkdir()
        link = root / "link"
        link.symlink_to(target, target_is_directory=True)
        with self.assertRaises(gate.KitError) as caught:
            gate.check_private(link / "work", "work")
        self.assertEqual(caught.exception.code, "private-path")

    def test_system_tmp_path_stays_allowed(self) -> None:
        parent = Path(tempfile.mkdtemp(prefix="deck-tmp-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        # macOS /tmp resolves to /private/tmp; the system root is not private.
        gate.check_private(parent / "work", "work")


class LaneScriptTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = (ROOT / "scripts" / "linux-lane.sh").read_text()

    def test_pinned_image_and_labels(self) -> None:
        self.assertIn(
            "ubuntu:26.04@sha256:"
            "6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c",
            self.text)
        self.assertIn("gamebloke.project=gamebloke", self.text)
        self.assertIn("gamebloke.task=linux-lane-", self.text)

    def test_retain_module_platform_and_build(self) -> None:
        self.assertIn("retain-module", self.text)
        self.assertIn("--platform linux/amd64", self.text)
        self.assertIn("cmake --build --preset ci --target gamebloke_libretro "
                      "--parallel 2", self.text)
        self.assertIn("cp build/ci/gamebloke_libretro.so /out/", self.text)
        self.assertIn('"$(uname -m)" = x86_64', self.text)

    def test_retain_module_resolves_the_output_before_the_guard(self) -> None:
        self.assertIn('out_dir=$(cd "$out_dir" && pwd -P)', self.text)
        self.assertIn('"$root"|"$root"/*)', self.text)

    def test_retain_module_refuses_symlink_into_checkout(self) -> None:
        build = ROOT / "build"
        if not build.is_dir():
            self.skipTest("no build directory")
        target = Path(tempfile.mkdtemp(prefix="deck-lane-target-", dir=build))
        self.addCleanup(shutil.rmtree, target, ignore_errors=True)
        link_parent = Path(tempfile.mkdtemp(prefix="deck-lane-link-"))
        self.addCleanup(shutil.rmtree, link_parent, ignore_errors=True)
        link = link_parent / "out"
        link.symlink_to(target, target_is_directory=True)
        completed = subprocess.run(
            ["sh", str(ROOT / "scripts" / "linux-lane.sh"), "retain-module",
             str(link)], capture_output=True, text=True)
        self.assertEqual(completed.returncode, 2, completed.stderr)
        self.assertIn("not allowed", completed.stderr)

    def test_retain_module_refuses_symlink_into_private(self) -> None:
        # The argument is clean; only the resolved target names a private
        # directory, so the check must run on the resolved path.
        parent = Path(tempfile.mkdtemp(prefix="deck-lane-private-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        target = parent / "private"
        target.mkdir()
        link_parent = Path(tempfile.mkdtemp(prefix="deck-lane-clean-"))
        self.addCleanup(shutil.rmtree, link_parent, ignore_errors=True)
        link = link_parent / "out"
        link.symlink_to(target, target_is_directory=True)
        completed = subprocess.run(
            ["sh", str(ROOT / "scripts" / "linux-lane.sh"), "retain-module",
             str(link)], capture_output=True, text=True)
        self.assertEqual(completed.returncode, 2, completed.stderr)
        self.assertIn("not allowed", completed.stderr)

    def test_usage_mentions_retain_module(self) -> None:
        self.assertIn("retain-module <out-dir>", self.text)


class DeckRefusalTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-refusal-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _stub_retroarch(self) -> Path:
        marker = self.tmp / "launched"
        stub = self.tmp / "retroarch-stub"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "open(%r, 'w').write('launched')\n" % str(marker))
        stub.chmod(0o755)
        return stub

    def _argv(self, package: Path, core: Path, fixture: Path,
              core_sha: str, stub: Path) -> List[str]:
        return ["deck", "--core", str(core), "--expect-core-sha256", core_sha,
                "--fixture", str(fixture), "--work", str(self.tmp / "work"),
                "--retroarch", str(stub), "--frames", "600",
                "--time-bound", "5"]

    def test_core_digest_mismatch_refuses_before_launch(self) -> None:
        package, core, fixture, fixture_sha, _core_sha = make_package(self.tmp)
        stub = self._stub_retroarch()
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(
                self._argv(package, core, fixture, "0" * 64, stub),
                cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: core-digest-mismatch", out)
        self.assertFalse((self.tmp / "launched").exists())

    def test_fixture_digest_mismatch_refuses_before_launch(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self._stub_retroarch()
        fixture.write_bytes(b"changed fixture")
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(
                self._argv(package, core, fixture, core_sha, stub),
                cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: fixture-digest-mismatch", out)
        self.assertFalse((self.tmp / "launched").exists())

    def test_kit_digest_mismatch_refuses_before_launch(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self._stub_retroarch()
        sums = package / "SHA256SUMS"
        lines = sums.read_text().splitlines()
        lines = ["%s  %s" % ("0" * 64, line.split("  ", 1)[1])
                 if line.endswith("deck-qualification.py") else line
                 for line in lines]
        sums.write_text("\n".join(lines) + "\n")
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(
                self._argv(package, core, fixture, core_sha, stub),
                cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: kit-digest-mismatch", out)
        self.assertFalse((self.tmp / "launched").exists())

    def test_missing_manifest_refuses(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self._stub_retroarch()
        (package / "SHA256SUMS").unlink()
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(
                self._argv(package, core, fixture, core_sha, stub),
                cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: kit-manifest-missing", out)
        self.assertFalse((self.tmp / "launched").exists())

    def test_frames_below_minimum_refuses(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self._stub_retroarch()
        argv = self._argv(package, core, fixture, core_sha, stub)
        argv[argv.index("--frames") + 1] = "10"
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: frames-below-minimum", out)
        self.assertFalse((self.tmp / "launched").exists())

    def test_time_bound_below_minimum_refuses(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self._stub_retroarch()
        argv = self._argv(package, core, fixture, core_sha, stub)
        argv[argv.index("--time-bound") + 1] = "599"
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: time-bound-invalid", out)
        self.assertFalse((self.tmp / "launched").exists())

    def test_empty_binding_constant_refuses(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self._stub_retroarch()
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha,
                     EXPECTED_HLE_SERVICES=()):
            code, out, _err = run_gate(
                self._argv(package, core, fixture, core_sha, stub),
                cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: binding-constant-empty", out)
        self.assertFalse((self.tmp / "launched").exists())


class TelemetryStreamTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-stream-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_missing_file_log_falls_back_to_stdout(self) -> None:
        startup = self.tmp / "retroarch.stdout.log"
        startup.write_text(telemetry_line("window") + "\n")
        text, source = gate.telemetry_stream(startup,
                                             self.tmp / "missing.log")
        self.assertEqual(source, str(startup))
        self.assertIn("kind=window", text)

    def test_oversized_log_refused(self) -> None:
        log = self.tmp / "retroarch.log"
        log.write_text("x" * 16)
        with Patched(LOG_LIMIT=8):
            with self.assertRaises(gate.KitError) as caught:
                gate.telemetry_stream(None, log)
        self.assertEqual(caught.exception.code, "log-too-large")


class StubLaunchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-stub-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # A stub launch must not spend five seconds sampling the real host.
        # Individual tests override this with a busy host block.
        old_host_condition = gate.host_condition
        gate.host_condition = fast_host_condition
        self.addCleanup(setattr, gate, "host_condition", old_host_condition)

    def _stub_retroarch(self, listen: bool, *,
                        fixture: Optional[Path] = None,
                        status: str = "PLAYING",
                        system_id: str = "game_boy_advance",
                        crc: Optional[str] = None,
                        basename: Optional[str] = None,
                        commands: Optional[Path] = None,
                        child_pid: Optional[Path] = None,
                        windows: Optional[List[str]] = None,
                        session: Optional[str] = None,
                        session_before_quit: bool = False,
                        nonce_capture: Optional[Path] = None) -> Path:
        packets = self.tmp / "packets.txt"
        if fixture is None:
            fixture = self.tmp / "package" / "rkanoid-fast-smoke.gba"
        if session is None:
            session = deck_session_line(sha256_file(fixture))
        if windows is None:
            windows = [telemetry_line("window", frames=300,
                                      wall_ns=5_000_000_000)
                       for _ in range(4)]
        reply = status_reply(fixture, status=status, system_id=system_id,
                             crc=crc, basename=basename)

        def log_command(name: str) -> str:
            if commands is None:
                return ""
            return ("        with open(%r, 'a') as log:\n"
                    "            log.write(%r + '\\n')\n" %
                    (str(commands), name))

        nonce_capture_line = ""
        if nonce_capture is not None:
            nonce_capture_line = (
                "open(%r, 'w').write(os.environ.get("
                "'GAMEBLOKE_RUN_NONCE', ''))\n" % str(nonce_capture))
        initial_session = ""
        if session_before_quit and session:
            initial_session = "    log.write(session + '\\n')\n"
        final_session = ""
        if not session_before_quit:
            final_session = ("with open(log_path, 'a') as log:\n"
                             "    log.write(session + '\\n')\n"
                             "    log.flush()\n")

        bind_udp = (
            "cmd = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "cmd.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            "cmd.bind(('127.0.0.1', int(values['network_cmd_port'])))\n"
            "cmd.settimeout(10.0)\n"
            "while True:\n"
            "    try:\n"
            "        data, addr = cmd.recvfrom(1024)\n"
            "    except socket.timeout:\n"
            "        break\n"
            "    if data.startswith(b'VERSION'):\n" +
            log_command("VERSION") +
            "        cmd.sendto(b'1.19.0\\n', addr)\n"
            "    elif data.startswith(b'GET_STATUS'):\n" +
            log_command("GET_STATUS") +
            "        cmd.sendto(%r.encode(), addr)\n" % reply +
            "    elif data.startswith(b'QUIT'):\n" +
            log_command("QUIT") +
            "        break\n" +
            final_session +
            "cmd.close()\n"
        ) if listen else (
            "time.sleep(10.0)\n"
        )
        child = ""
        if child_pid is not None:
            child = (
                "child = subprocess.Popen([sys.executable, '-c', "
                "'import time; time.sleep(60)'])\n"
                "open(%r, 'w').write(str(child.pid))\n" % str(child_pid))
        stub = self.tmp / ("retroarch-stub-%d" % len(list(
            self.tmp.iterdir())))
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import os, socket, subprocess, sys, threading, time\n"
            "config = sys.argv[sys.argv.index('--config') + 1]\n"
            "values = {}\n"
            "for line in open(config):\n"
            "    if '=' in line:\n"
            "        key, value = line.split('=', 1)\n"
            "        values[key.strip()] = value.strip().strip('\"')\n"
            "log_path = values['log_path']\n"
            "session = %r\n" % session +
            "nonce = os.environ.get('GAMEBLOKE_RUN_NONCE', '0123456789abcdef0123456789abcdef')\n"
            "if nonce:\n"
            "    session = session.replace('__RUN_NONCE__', nonce)\n" +
            nonce_capture_line +
            "with open(log_path, 'a') as log:\n"
            "    log.write('[Core] Version: \"0.3.0+test\"\\n')\n"
            "    log.write('[INFO] Version: 1.19.0\\n')\n"
            "    for line in %r:\n"
            "        log.write(line + '\\n')\n" % windows +
            initial_session +
            "    log.flush()\n"
            "udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "udp.bind(('127.0.0.1', "
            "int(values['network_remote_base_port'])))\n"
            "def record():\n"
            "    with open(%r, 'w') as out:\n" % str(packets) +
            "        while True:\n"
            "            data, _ = udp.recvfrom(1024)\n"
            "            out.write(data.hex() + '\\n')\n"
            "            out.flush()\n"
            "threading.Thread(target=record, daemon=True).start()\n" +
            child +
            bind_udp +
            "time.sleep(0.2)\n")
        stub.chmod(0o755)
        return stub

    def _package(self) -> Tuple[Path, Path, Path, str, str]:
        package = self.tmp / "package"
        if not package.exists():
            return make_package(self.tmp)
        sums = package_sums(package)
        return (package, package / "gamebloke_libretro.so",
                package / "rkanoid-fast-smoke.gba",
                sums["rkanoid-fast-smoke.gba"],
                sums["gamebloke_libretro.so"])

    def _run_deck(self, listen: bool, work_name: str = "work",
                  argv_extra: Optional[List[str]] = None,
                  patched: Optional[Dict[str, Any]] = None,
                  **stub: Any) -> Tuple[int, str, str, Path]:
        package, core, fixture, fixture_sha, core_sha = self._package()
        stub_path = self._stub_retroarch(listen, fixture=fixture, **stub)
        work = self.tmp / work_name
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub_path), "--frames", "1200",
                "--time-bound", "600"] + list(argv_extra or [])
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha,
                     **(patched or {})):
            code, out, err = run_gate(argv, cwd=package)
        return code, out, err, self.tmp / "packets.txt"

    def test_stub_launch_summary_and_packets(self) -> None:
        code, out, err, packets = self._run_deck(listen=True)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.count(gate.SUMMARY_HEADER), 1)
        lines = out.splitlines()
        start = lines.index(gate.SUMMARY_HEADER)
        end = lines.index(gate.SUMMARY_FOOTER)
        block = lines[start + 1:end]
        self.assertEqual(block[0], "mode: deck")
        keys = [line.split(": ", 1)[0] for line in block[1:]]
        self.assertEqual(tuple(keys), gate.DECK_SUMMARY_FIELDS)
        values = {line.split(": ", 1)[0]: line.split(": ", 1)[1]
                  for line in block[1:]}
        self.assertEqual(values["result"], "PASS")
        self.assertEqual(values["profile"], "agb-hle")
        self.assertEqual(values["hle_services"],
                         ",".join(gate.EXPECTED_HLE_SERVICES))
        self.assertEqual(values["schedule"], gate.EXPECTED_SCHEDULE)
        self.assertEqual(values["fixture_id"], "rkanoid-fast-smoke")
        self.assertEqual(values["frames"], "1200")
        self.assertEqual(values["fps_milli"], "60000")
        self.assertEqual(values["guest_fps"], "60.000")
        self.assertEqual(values["realtime_ratio"], "1.005")
        self.assertEqual(values["audio_status"], "available")
        self.assertEqual(values["window_verdict"], "native")
        self.assertEqual(values["measured_frames"], "900")
        self.assertEqual(values["decision_rule"], gate.DECISION_RULE)
        self.assertEqual(values["qualification"], "canonical-v1")
        self.assertEqual(values["input_timeline_sha256"],
                         gate.EXPECTED_INPUT_TIMELINE_SHA256)
        self.assertEqual(values["build_id"],
                         gate.manifest_values()["build_id"])
        self.assertEqual(values["rom_sha256"], values["fixture_sha256"])
        self.assertEqual(values["hle_mask"], str(gate.expected_hle_mask()))
        self.assertEqual(values["guest_cycles"],
                         str(1200 * gate.FRAME_CYCLES))
        self.assertEqual(values["guest_instructions"],
                         str((1200 * gate.FRAME_CYCLES) // 2))
        self.assertEqual(len(values["semantic_digest"]), 64)
        self.assertEqual(values["session_source"], "core")
        self.assertEqual(values["core_version"],
                         gate.manifest_values()["build_id"])
        self.assertEqual(values["retroarch_version"], "1.19.0")
        self.assertTrue(packets.exists())
        records = [struct.unpack("<iiiiH2x", bytes.fromhex(line))
                   for line in packets.read_text().splitlines()]
        self.assertEqual(records, [
            (0, 1, 0, 3, 1), (0, 1, 0, 3, 0),
            (0, 1, 0, 8, 1), (0, 1, 0, 8, 0),
            (0, 1, 0, 7, 1), (0, 1, 0, 7, 0),
        ])

    def test_stub_launch_records_the_host_block(self) -> None:
        code, out, err, _packets = self._run_deck(True, work_name="work-host")
        self.assertEqual(code, 0, err)
        values = summary_values(out)
        for key in gate.HOST_RECORD_FIELDS:
            self.assertIn(key, values)
        self.assertEqual(values["psi_cpu_some_avg10"], "1.00")
        self.assertEqual(values["load_norm_max"], "0.300")
        self.assertRegex(values["kit_cpu_wall"], r"^[0-9]+\.[0-9]{3}$")
        self.assertEqual(values["audio_latency"], "64")
        self.assertIn(values["session_mode"], ("desktop", "gaming", "unknown"))
        self.assertIn(values["power_source"], ("ac", "battery", "unknown"))
        self.assertTrue(values["host_os_id"])
        self.assertTrue(values["kernel_release"])

    def test_busy_host_refuses_unmeasured_host_contended(self) -> None:
        def busy_host(*_args: Any, **_kwargs: Any) -> Dict[str, Any]:
            host = dict(FAST_HOST)
            host["load_norm_max"] = "2.000"
            host["_load_max_raw"] = 2.0
            return host

        code, out, err, _packets = self._run_deck(
            True, work_name="work-busy",
            patched={"host_condition": busy_host})
        self.assertEqual(code, 2, err)
        self.assertIn("unmeasured-host-contended", err)
        self.assertIn("result: REFUSED", out)
        self.assertNotIn("result: PASS", out)

    def test_host_sampled_before_launch_and_verdict_after_session(self) -> None:
        events: List[str] = []
        real_single = gate.single_session_line
        real_popen = gate.subprocess.Popen

        def spy_single(text: str) -> Dict[str, Any]:
            result = real_single(text)
            events.append("session")
            return result

        def spy_popen(*args: Any, **kwargs: Any) -> Any:
            events.append("launch")
            return real_popen(*args, **kwargs)

        def spy_host(*_args: Any, **_kwargs: Any) -> Dict[str, Any]:
            events.append("host")
            return dict(FAST_HOST)

        def spy_verdict(*_args: Any, **_kwargs: Any) -> str:
            events.append("verdict")
            return "measured"

        # Build the package before the Popen spy is active: the compiler stub
        # uses subprocess.run, which would otherwise register as the launch.
        self._package()
        with unittest.mock.patch.object(
                gate, "single_session_line", new=spy_single), \
                unittest.mock.patch.object(
                    gate.subprocess, "Popen", new=spy_popen):
            code, _out, err, _packets = self._run_deck(
                True, work_name="work-order",
                patched={"host_condition": spy_host,
                         "idle_verdict": spy_verdict})
        self.assertEqual(code, 0, err)
        self.assertLess(events.index("host"), events.index("launch"))
        self.assertLess(events.index("launch"), events.index("session"))
        self.assertLess(events.index("session"), events.index("verdict"))

    def test_run_nonce_reaches_the_child_environment(self) -> None:
        capture = self.tmp / "child-nonce.txt"
        code, _out, err, _packets = self._run_deck(
            True, work_name="work-nonce", nonce_capture=capture)
        self.assertEqual(code, 0, err)
        recorded = json.loads(
            (self.tmp / "work-nonce" / "deck.json").read_text())["run_nonce"]
        self.assertRegex(recorded, r"^[0-9a-f]{32}$")
        self.assertEqual(capture.read_text().strip(), recorded)

    def test_control_run_is_labeled_and_not_a_result(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self._stub_retroarch(listen=True)
        work = self.tmp / "work-control"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "1200",
                "--time-bound", "10", "--control", "--video-driver", "null"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, err = run_gate(argv, cwd=package)
        self.assertEqual(code, 0, err)
        self.assertIn("mode: deck-control", out)
        self.assertIn("video_driver: null", out)
        self.assertIn("input_driver: udev", out)
        self.assertIn("audio_driver: null", out)
        self.assertIn("session_source: core", out)
        lines = out.splitlines()
        start = lines.index(gate.SUMMARY_HEADER)
        end = lines.index(gate.SUMMARY_FOOTER)
        block = self.tmp / "control-block.txt"
        block.write_text("\n".join(lines[start:end + 1]) + "\n")
        code, _vout, verr = run_gate(
            ["validate-result", "--block", str(block), "--package",
             str(package)], cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("result-mode-mismatch", verr)

    def test_prefixed_telemetry_lines_are_ingested(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        # The exact shape RetroArch 1.22.2 emitted on the Deck: prefixed, with
        # no '[Core] Version:' line anywhere in the log.
        session = deck_session_line(fixture_sha)
        windows = "\n".join(
            "print('[libretro INFO] ' + %r)" %
            telemetry_line("window", frames=300, wall_ns=5_000_000_000)
            for _ in range(4))
        stub = self.tmp / "retroarch-stub-prefixed"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import os, socket, sys, time\n"
            "config = sys.argv[sys.argv.index('--config') + 1]\n"
            "values = {}\n"
            "for line in open(config):\n"
            "    if '=' in line:\n"
            "        key, value = line.split('=', 1)\n"
            "        values[key.strip()] = value.strip().strip('\"')\n"
            "print('[INFO] [Core] Version: \"0.3.0+test\"')\n"
            "print('[INFO] Version: 1.19.0')\n" +
            windows + "\n"
            "session = %r\n" % session +
            "nonce = os.environ.get('GAMEBLOKE_RUN_NONCE', '0123456789abcdef0123456789abcdef')\n"
            "if nonce:\n"
            "    session = session.replace('__RUN_NONCE__', nonce)\n"
            "print(session)\n"
            "sys.stdout.flush()\n"
            "udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "udp.bind(('127.0.0.1', int(values['network_cmd_port'])))\n"
            "udp.settimeout(0.2)\n"
            "end = time.time() + 8.0\n"
            "while time.time() < end:\n"
            "    try:\n"
            "        data, addr = udp.recvfrom(1024)\n"
            "    except socket.timeout:\n"
            "        continue\n"
            "    if data.startswith(b'VERSION'):\n"
            "        udp.sendto(b'1.19.0\\n', addr)\n"
            "    elif data.startswith(b'GET_STATUS'):\n"
            "        udp.sendto(%r.encode(), addr)\n" %
            status_reply(fixture) +
            "    elif data.startswith(b'QUIT'):\n"
            "        break\n")
        stub.chmod(0o755)
        work = self.tmp / "work-prefixed"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "1200",
                "--time-bound", "600"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, err = run_gate(argv, cwd=package)
        self.assertEqual(code, 0, err)
        self.assertIn("mode: deck", out)
        self.assertIn("frames: 1200", out)
        self.assertIn("window_verdict: native", out)

    def test_streams_are_not_double_counted(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        window = telemetry_line("window", frames=300,
                                wall_ns=5_000_000_000)
        stub = self.tmp / "retroarch-stub-both-streams"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import socket, sys, time\n"
            "config = sys.argv[sys.argv.index('--config') + 1]\n"
            "values = {}\n"
            "for line in open(config):\n"
            "    if '=' in line:\n"
            "        key, value = line.split('=', 1)\n"
            "        values[key.strip()] = value.strip().strip('\"')\n"
            "with open(values['log_path'], 'a') as log:\n"
            "    log.write('[INFO] [Core] Version: \"0.3.0+test\"\\n')\n"
            "    log.write(%r + '\\n')\n" % window +
            "print('[INFO] [Core] Version: \"0.3.0+test\"')\n"
            "print('[libretro INFO] ' + %r)\n" % window +
            "sys.stdout.flush()\n"
            "udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "udp.bind(('127.0.0.1', int(values['network_cmd_port'])))\n"
            "udp.settimeout(0.2)\n"
            "end = time.time() + 8.0\n"
            "while time.time() < end:\n"
            "    try:\n"
            "        data, addr = udp.recvfrom(1024)\n"
            "    except socket.timeout:\n"
            "        continue\n"
            "    if data.startswith(b'VERSION'):\n"
            "        udp.sendto(b'1.19.0\\n', addr)\n"
            "    elif data.startswith(b'GET_STATUS'):\n"
            "        udp.sendto(%r.encode(), addr)\n" %
            status_reply(fixture) +
            "    elif data.startswith(b'QUIT'):\n"
            "        break\n")
        stub.chmod(0o755)
        work = self.tmp / "work-both-streams"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "600",
                "--time-bound", "2", "--control", "--video-driver", "null"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2, err)
        # One 300-frame window appears in both streams; consuming both would
        # reach 600 and falsely satisfy the target. The run must refuse the
        # short workload instead of reporting PASS, and the refusal detail
        # proves only one stream was counted.
        self.assertIn("reason: frame-target-unreached", out)
        self.assertIn("recorded 300 of 600 frames", err)

    def test_control_synthesizes_session_from_windows(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        windows = [telemetry_line("window", frames=300,
                                  wall_ns=5_000_000_000)
                   for _ in range(4)]
        stub = self.tmp / "retroarch-stub-windows"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import socket, sys, time\n"
            "config = sys.argv[sys.argv.index('--config') + 1]\n"
            "values = {}\n"
            "for line in open(config):\n"
            "    if '=' in line:\n"
            "        key, value = line.split('=', 1)\n"
            "        values[key.strip()] = value.strip().strip('\"')\n"
            "with open(values['log_path'], 'a') as log:\n"
            "    log.write('[Core] Version: \"0.3.0+test\"\\n')\n"
            "    log.write('[INFO] Version: 1.19.0\\n')\n"
            "    for line in %r:\n"
            "        log.write(line + '\\n')\n"
            "    log.flush()\n" % windows +
            "udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "udp.bind(('127.0.0.1', int(values['network_cmd_port'])))\n"
            "udp.settimeout(0.2)\n"
            "end = time.time() + 8.0\n"
            "while time.time() < end:\n"
            "    try:\n"
            "        data, addr = udp.recvfrom(1024)\n"
            "    except socket.timeout:\n"
            "        continue\n"
            "    if data.startswith(b'VERSION'):\n"
            "        udp.sendto(b'1.19.0\\n', addr)\n"
            "    elif data.startswith(b'GET_STATUS'):\n"
            "        udp.sendto(%r.encode(), addr)\n" %
            status_reply(fixture) +
            "    elif data.startswith(b'QUIT'):\n"
            "        break\n")
        stub.chmod(0o755)
        work = self.tmp / "work-windows"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "1200",
                "--time-bound", "5", "--control", "--video-driver", "null"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, err = run_gate(argv, cwd=package)
        self.assertEqual(code, 0, err)
        self.assertIn("mode: deck-control", out)
        self.assertIn("session_source: windows", out)
        self.assertIn("audio_status: available", out)
        for verdict_key in ("window_verdict", "pacing", "measured_frames",
                            "measured_cycles", "measured_wall_ns",
                            "window_ratio", "decision_rule",
                            "input_timeline_sha256", "qualification"):
            self.assertNotIn(verdict_key, out)

    def test_comparability_run_is_labelled(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        session = telemetry_line(
            "session", frames=600, wall_ns=10_000_000_000,
            input_timeline_sha256=gate.EXPECTED_INPUT_TIMELINE_SHA256,
            qualification="canonical-v1",
            build_id=gate.manifest_values()["build_id"],
            rom_sha256=fixture_sha, run_nonce=NONCE)
        windows = [telemetry_line("window", frames=300,
                                  wall_ns=5_000_000_000)
                   for _ in range(2)]
        stub = self.tmp / "retroarch-stub-comparability"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import socket, sys, time\n"
            "config = sys.argv[sys.argv.index('--config') + 1]\n"
            "values = {}\n"
            "for line in open(config):\n"
            "    if '=' in line:\n"
            "        key, value = line.split('=', 1)\n"
            "        values[key.strip()] = value.strip().strip('\"')\n"
            "log_path = values['log_path']\n"
            "with open(log_path, 'a') as log:\n"
            "    log.write('[Core] Version: \"0.3.0+test\"\\n')\n"
            "    log.write('[INFO] Version: 1.19.0\\n')\n"
            "    for line in %r:\n"
            "        log.write(line + '\\n')\n"
            "    log.flush()\n" % windows +
            "udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            "udp.bind(('127.0.0.1', int(values['network_cmd_port'])))\n"
            "udp.settimeout(10.0)\n"
            "while True:\n"
            "    try:\n"
            "        data, addr = udp.recvfrom(1024)\n"
            "    except socket.timeout:\n"
            "        break\n"
            "    if data.startswith(b'VERSION'):\n"
            "        udp.sendto(b'1.19.0\\n', addr)\n"
            "    elif data.startswith(b'GET_STATUS'):\n"
            "        udp.sendto(%r.encode(), addr)\n" %
            status_reply(fixture) +
            "    elif data.startswith(b'QUIT'):\n"
            "        break\n"
            "with open(log_path, 'a') as log:\n"
            "    log.write(%r + '\\n')\n"
            "    log.flush()\n"
            "udp.close()\n" % session)
        stub.chmod(0o755)
        work = self.tmp / "work-comparability"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "600",
                "--time-bound", "600"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha,
                     write_run_nonce=lambda work: NONCE):
            code, out, err = run_gate(argv, cwd=package)
        self.assertEqual(code, 0, err)
        self.assertIn("window_verdict: comparability", out)
        self.assertIn("measured_frames: 600", out)
        self.assertNotIn("window_verdict: native", out)

    def test_load_gap_passes_on_window_fails_on_session(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        # Four native windows, then a session whose clock carries a 1 s
        # startup gap. The window verdict must stay native; the session ratio
        # is a labelled cross-check and falls below 1.0.
        session = telemetry_line(
            "session", frames=1200, wall_ns=21_000_000_000,
            input_timeline_sha256=gate.EXPECTED_INPUT_TIMELINE_SHA256,
            qualification="canonical-v1",
            build_id=gate.manifest_values()["build_id"],
            rom_sha256=fixture_sha, run_nonce=NONCE)
        windows = [telemetry_line("window", frames=300,
                                  wall_ns=5_000_000_000)
                   for _ in range(4)]
        stub = self.tmp / "retroarch-stub-load-gap"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import socket, sys, time\n"
            "config = sys.argv[sys.argv.index('--config') + 1]\n"
            "values = {}\n"
            "for line in open(config):\n"
            "    if '=' in line:\n"
            "        key, value = line.split('=', 1)\n"
            "        values[key.strip()] = value.strip().strip('\"')\n"
            "log_path = values['log_path']\n"
            "with open(log_path, 'a') as log:\n"
            "    log.write('[Core] Version: \"0.3.0+test\"\\n')\n"
            "    log.write('[INFO] Version: 1.19.0\\n')\n"
            "    for line in %r:\n"
            "        log.write(line + '\\n')\n"
            "    log.flush()\n" % windows +
            "udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            "udp.bind(('127.0.0.1', int(values['network_cmd_port'])))\n"
            "udp.settimeout(10.0)\n"
            "while True:\n"
            "    try:\n"
            "        data, addr = udp.recvfrom(1024)\n"
            "    except socket.timeout:\n"
            "        break\n"
            "    if data.startswith(b'VERSION'):\n"
            "        udp.sendto(b'1.19.0\\n', addr)\n"
            "    elif data.startswith(b'GET_STATUS'):\n"
            "        udp.sendto(%r.encode(), addr)\n" %
            status_reply(fixture) +
            "    elif data.startswith(b'QUIT'):\n"
            "        break\n"
            "with open(log_path, 'a') as log:\n"
            "    log.write(%r + '\\n')\n"
            "    log.flush()\n"
            "udp.close()\n" % session)
        stub.chmod(0o755)
        work = self.tmp / "work-load-gap"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "1200",
                "--time-bound", "600"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha,
                     write_run_nonce=lambda work: NONCE):
            code, out, err = run_gate(argv, cwd=package)
        self.assertEqual(code, 0, err)
        self.assertIn("window_verdict: native", out)
        values = {line.split(": ", 1)[0]: line.split(": ", 1)[1]
                  for line in out.splitlines()
                  if ": " in line and line.split(": ", 1)[0] in
                  ("realtime_ratio", "window_ratio")}
        self.assertLess(float(values["realtime_ratio"]), 1.0)
        self.assertGreater(float(values["window_ratio"]), 1.0)

    def test_video_driver_requires_control(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        work = self.tmp / "work-driver"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--frames", "600", "--time-bound", "5",
                "--video-driver", "null"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: control-flag-required", out)

    def test_input_driver_requires_control(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        work = self.tmp / "work-input-driver"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--frames", "600", "--time-bound", "5",
                "--input-driver", "udev"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: control-flag-required", out)

    def test_control_requires_video_driver(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        work = self.tmp / "work-control-missing"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--frames", "600", "--time-bound", "5", "--control"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: control-driver-missing", out)

    def test_early_exit_reported_separately(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self.tmp / "retroarch-stub-early-exit"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "config = sys.argv[sys.argv.index('--config') + 1]\n"
            "values = {}\n"
            "for line in open(config):\n"
            "    if '=' in line:\n"
            "        key, value = line.split('=', 1)\n"
            "        values[key.strip()] = value.strip().strip('\"')\n"
            "with open(values['log_path'], 'a') as log:\n"
            "    log.write('[ERROR] [Video] Cannot open video driver. Exiting...\\n')\n"
            "sys.exit(1)\n")
        stub.chmod(0o755)
        work = self.tmp / "work-early-exit"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "600",
                "--time-bound", "600"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: retroarch-exited-early", out)
        self.assertNotIn("reason: command-interface-unreachable", out)
        startup = work / "retroarch.stdout.log"
        self.assertTrue(startup.exists())
        self.assertIn("Cannot open video driver", (work / "retroarch.log").read_text())
        # The refusal detail on stderr is redacted: the raw log tail never
        # reaches stderr, while the log file itself still holds it.
        self.assertIn("retroarch-exited-early", _err)
        self.assertNotIn("Cannot open video driver", _err)

    def test_unreachable_command_interface_refuses(self) -> None:
        package, core, fixture, fixture_sha, core_sha = make_package(self.tmp)
        stub = self._stub_retroarch(listen=False)
        work = self.tmp / "work"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "600",
                "--time-bound", "600"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, _err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("reason: command-interface-unreachable", out)
        packets = self.tmp / "packets.txt"
        self.assertTrue(not packets.exists() or packets.read_text() == "")
        self.assertTrue((work / "deck.json").exists())

    def test_work_directory_not_fresh_refused(self) -> None:
        package, core, fixture, fixture_sha, core_sha = self._package()
        work = self.tmp / "work-not-fresh"
        work.mkdir()
        (work / "stale.log").write_text("old session line\n")
        marker = self.tmp / "launched"
        stub = self.tmp / "retroarch-stub-marker"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "open(%r, 'w').write('launched')\n" % str(marker))
        stub.chmod(0o755)
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "1200",
                "--time-bound", "600"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, err = run_gate(argv, cwd=package)
        self.assertEqual(code, 2)
        self.assertIn("work-not-fresh", err)
        self.assertNotIn("result: PASS", out)
        self.assertFalse(marker.exists())

    def test_allocated_ports_are_unique_and_used(self) -> None:
        first = self._run_deck(listen=True, work_name="work-ports-1")
        second = self._run_deck(listen=True, work_name="work-ports-2")
        self.assertEqual(first[0], 0, first[2])
        self.assertEqual(second[0], 0, second[2])

        def ports(work: Path) -> Tuple[int, int]:
            values: Dict[str, str] = {}
            for line in (work / "retroarch.cfg").read_text().splitlines():
                if " = " in line:
                    key, value = line.split(" = ", 1)
                    values[key] = value.strip().strip('"')
            return (int(values["network_cmd_port"]),
                    int(values["network_remote_base_port"]))

        first_ports = ports(self.tmp / "work-ports-1")
        second_ports = ports(self.tmp / "work-ports-2")
        self.assertEqual(len(set(first_ports)), 2)
        self.assertEqual(len(set(second_ports)), 2)
        self.assertNotEqual(first_ports, second_ports)

    def test_status_mismatch_refused(self) -> None:
        cases = (
            ("PAUSED", "game_boy_advance", None, None),
            ("PLAYING", "game_boy", None, None),
            ("PLAYING", "game_boy_advance", "00000000", None),
            ("PLAYING", "game_boy_advance", None, "other.gba"),
        )
        for index, (status, system_id, crc, basename) in enumerate(cases):
            with self.subTest(status=status, system_id=system_id, crc=crc,
                              basename=basename):
                code, out, err, _packets = self._run_deck(
                    True, work_name="work-status-%d" % index,
                    status=status, system_id=system_id, crc=crc,
                    basename=basename)
                self.assertEqual(code, 2, err)
                self.assertIn("status-mismatch", err)
                self.assertNotIn("result: PASS", out)

    def test_process_group_stop_leaves_no_child(self) -> None:
        child_pid_path = self.tmp / "child.pid"
        code, _out, err, _packets = self._run_deck(
            True, child_pid=child_pid_path)
        self.assertEqual(code, 0, err)
        self.assertTrue(child_pid_path.exists())
        pid = int(child_pid_path.read_text())
        deadline = time.monotonic() + 5.0
        alive = True
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                alive = False
                break
            time.sleep(0.05)
        self.assertFalse(alive, "the stub child survived the process-group stop")

    def test_fresh_nonce_is_32_hex(self) -> None:
        code, out, err, _packets = self._run_deck(
            True, work_name="work-nonce")
        self.assertEqual(code, 0, err)
        values = {line.split(": ", 1)[0]: line.split(": ", 1)[1]
                  for line in out.splitlines() if ": " in line}
        self.assertRegex(values["run_nonce"], r"^[0-9a-f]{32}$")
        self.assertEqual((self.tmp / "work-nonce" / "nonce").read_text(),
                         values["run_nonce"])

    def test_write_run_nonce_refuses_reuse(self) -> None:
        work = self.tmp / "work-nonce-reuse"
        work.mkdir()
        first = gate.write_run_nonce(work)
        self.assertRegex(first, r"^[0-9a-f]{32}$")
        with self.assertRaises(gate.KitError) as caught:
            gate.write_run_nonce(work)
        self.assertEqual(caught.exception.code, "nonce-reused")

    def test_deck_writes_and_records_every_performance_option(self) -> None:
        code, out, err, _packets = self._run_deck(
            True, work_name="work-pulse")
        self.assertEqual(code, 0, err)
        values = summary_values(out)
        self.assertEqual(values["audio_driver"], "pulse")
        self.assertEqual(values["pacing"], "uncapped")
        self.assertEqual(
            values["pacing_options_sha256"],
            gate.pacing_options_digest(gate.performance_options("pulse")))
        config = (self.tmp / "work-pulse" / "retroarch.cfg").read_text()
        for key, expected in gate.performance_options("pulse").items():
            lines = [line for line in config.splitlines()
                     if line.startswith(key + " = ")]
            self.assertEqual(len(lines), 1, key)
            self.assertEqual(lines[0], '%s = "%s"' % (key, expected))
        self.assertNotIn("gamebloke_hle", config)
        self.assertIn('global_core_options = "true"', config)
        core_options = (
            self.tmp / "work-pulse" / "core-options.cfg").read_text()
        self.assertIn('gamebloke_hle = "agb-hle"', core_options)
        self.assertIn('gamebloke_qualification = "canonical-v1"',
                      core_options)

    def test_deck_audio_driver_null_is_recorded(self) -> None:
        code, out, err, _packets = self._run_deck(
            True, work_name="work-null",
            argv_extra=["--audio-driver", "null"])
        self.assertEqual(code, 0, err)
        values = summary_values(out)
        self.assertEqual(values["audio_driver"], "null")
        config = (self.tmp / "work-null" / "retroarch.cfg").read_text()
        self.assertIn('audio_driver = "null"', config)

    def test_control_writes_null_audio_driver(self) -> None:
        package, core, fixture, fixture_sha, core_sha = self._package()
        stub = self._stub_retroarch(True, fixture=fixture)
        work = self.tmp / "work-control-audio"
        argv = ["deck", "--core", str(core), "--expect-core-sha256",
                core_sha, "--fixture", str(fixture), "--work", str(work),
                "--retroarch", str(stub), "--frames", "1200",
                "--time-bound", "10", "--control", "--video-driver", "null"]
        with Patched(KIT_PATH=package / "deck-qualification.py",
                     PINNED_FIXTURE_SHA256=fixture_sha):
            code, out, err = run_gate(argv, cwd=package)
        self.assertEqual(code, 0, err)
        self.assertEqual(summary_values(out)["audio_driver"], "null")
        config = (work / "retroarch.cfg").read_text()
        self.assertIn('audio_driver = "null"', config)

    def test_paced_options_refuse_before_launch(self) -> None:
        paced = tuple(
            (key, "true" if key == "audio_sync" else value)
            for key, value in gate.PERFORMANCE_OPTIONS)
        code, out, err, _packets = self._run_deck(
            True, work_name="work-paced",
            patched={"PERFORMANCE_OPTIONS": paced})
        self.assertEqual(code, 2, err)
        self.assertIn("unmeasured-pacing", err)
        self.assertNotIn("result: PASS", out)

    def test_observation_only_vsync_records_no_verdict(self) -> None:
        # The qualification run supports the verdict; the observation run must
        # record the same host-independent workload id and audio counters but
        # no verdict field.
        code, out, err, _packets = self._run_deck(True, work_name="work-qual")
        self.assertEqual(code, 0, err)
        qualification = summary_values(out)
        self.assertEqual(qualification["window_verdict"], "native")
        paced = tuple(
            (key, "true" if key == "video_vsync" else value)
            for key, value in gate.PERFORMANCE_OPTIONS)
        code, out, err, _packets = self._run_deck(
            True, work_name="work-observe", argv_extra=["--observation-only"],
            patched={"PERFORMANCE_OPTIONS": paced})
        self.assertEqual(code, 0, err)
        values = summary_values(out)
        self.assertEqual(tuple(values),
                         ("mode",) + gate.OBSERVATION_SUMMARY_FIELDS)
        self.assertEqual(values["pacing"], "vsync-paced")
        self.assertEqual(values["workload_id"], qualification["workload_id"])
        self.assertEqual(values["audio_sink"], "batch")
        self.assertEqual(values["audio_offered"], "3000")
        self.assertEqual(values["audio_accepted"], "3000")
        for key in ("window_verdict", "decision_rule", "qualification"):
            self.assertNotIn(key, values)

    def test_missing_qualification_echo_refuses_option_missing(self) -> None:
        session = telemetry_line(
            "session", frames=1200, wall_ns=20_000_000_000,
            input_timeline_sha256=None, qualification="off")
        code, _out, err, _packets = self._run_deck(
            True, work_name="work-echo-missing", session=session)
        self.assertEqual(code, 2, err)
        self.assertIn("unmeasured-option-missing", err)

    def test_different_echo_digest_refuses_timeline_mismatch(self) -> None:
        session = telemetry_line(
            "session", frames=1200, wall_ns=20_000_000_000,
            input_timeline_sha256="0" * 64,
            qualification="canonical-v1")
        code, _out, err, _packets = self._run_deck(
            True, work_name="work-echo-digest", session=session)
        self.assertEqual(code, 2, err)
        self.assertIn("unmeasured-timeline-mismatch", err)
        self.assertIn("timeline_mismatch", err)

    def test_missing_session_line_refuses_unmeasured(self) -> None:
        code, out, err, _packets = self._run_deck(
            True, work_name="work-missing-session", session="")
        self.assertEqual(code, 2, err)
        self.assertIn(gate.UNMEASURED_MISSING_SESSION, err)
        self.assertNotIn("result: PASS", out)

    def test_short_session_refuses_unmeasured(self) -> None:
        session = telemetry_line("session", frames=599,
                                 wall_ns=10_000_000_000)
        window = telemetry_line("window", frames=300,
                                wall_ns=5_000_000_000)
        code, out, err, _packets = self._run_deck(
            True, work_name="work-short", session=session,
            windows=[window], session_before_quit=True)
        self.assertEqual(code, 2, err)
        self.assertIn("unmeasured-short-session", err)
        self.assertNotIn("result: PASS", out)


class PacingReadbackTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-pacing-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.config = gate.write_retroarch_config(
            self.work, audio_driver="pulse")

    def test_read_back_matches_the_pinned_table(self) -> None:
        options = gate.read_pacing_options(self.config, "pulse")
        self.assertEqual(
            {key: str(value) for key, value in
             gate.performance_options("pulse").items()},
            options)
        self.assertEqual(gate.classify_pacing(options), "uncapped")

    def test_missing_key_refuses_option_missing(self) -> None:
        text = self.config.read_text().replace(
            'video_vsync = "false"\n', "")
        self.config.write_text(text)
        with self.assertRaises(gate.KitError) as caught:
            gate.read_pacing_options(self.config, "pulse")
        self.assertEqual(caught.exception.code, "unmeasured-option-missing")

    def test_changed_value_refuses_option_missing(self) -> None:
        text = self.config.read_text().replace(
            'video_vsync = "false"', 'video_vsync = "true"')
        self.config.write_text(text)
        with self.assertRaises(gate.KitError) as caught:
            gate.read_pacing_options(self.config, "pulse")
        self.assertEqual(caught.exception.code, "unmeasured-option-missing")

    def test_zero_and_zero_point_zero_are_equivalent(self) -> None:
        text = self.config.read_text().replace(
            'video_swap_interval = "0"',
            'video_swap_interval = "0.0"')
        self.config.write_text(text)
        options = gate.read_pacing_options(self.config, "pulse")
        self.assertEqual(options["video_swap_interval"], "0.0")

    def test_zero_point_zero_readback_digests_as_the_normalized_table(
            self) -> None:
        text = self.config.read_text().replace(
            'video_swap_interval = "0"',
            'video_swap_interval = "0.0"')
        self.config.write_text(text)
        options = gate.read_pacing_options(self.config, "pulse")
        self.assertEqual(
            gate.pacing_options_digest(options),
            gate.pacing_options_digest(gate.performance_options("pulse")))

    def test_write_core_options_is_the_hle_source(self) -> None:
        path = self.work / "core-options.cfg"
        gate.write_core_options(path, "canonical-v1")
        text = path.read_text()
        self.assertIn('gamebloke_hle = "agb-hle"', text)
        self.assertIn('gamebloke_qualification = "canonical-v1"', text)


class WindowDecisionTest(unittest.TestCase):
    def test_schema2_window_parses_cycles(self) -> None:
        line = telemetry_line("window", frames=300,
                              wall_ns=5_000_000_000,
                              window_cycles=84_268_800)
        parsed = gate.parse_telemetry_line(line)
        self.assertEqual(parsed["frames"], 300)
        self.assertEqual(parsed["window_cycles"], 84_268_800)
        self.assertIsNone(parsed["input_timeline_sha256"])

    def test_schema1_window_refused(self) -> None:
        line = telemetry_line("window").replace("schema=2", "schema=1")
        with self.assertRaises(gate.KitError) as caught:
            gate.parse_telemetry_line(line)
        self.assertEqual(caught.exception.code, "telemetry-malformed")

    def test_session_echo_parses(self) -> None:
        line = telemetry_line(
            "session",
            input_timeline_sha256=gate.EXPECTED_INPUT_TIMELINE_SHA256,
            qualification="canonical-v1")
        parsed = gate.parse_telemetry_line(line)
        self.assertEqual(parsed["qualification"], "canonical-v1")
        self.assertEqual(parsed["input_timeline_sha256"],
                         gate.EXPECTED_INPUT_TIMELINE_SHA256)

    def _windows(self, cycles: int = 84_268_800,
                 wall_ns: int = 5_000_000_000,
                 count: int = 4) -> List[Dict[str, Any]]:
        return [gate.parse_telemetry_line(
            telemetry_line("window", frames=300, wall_ns=wall_ns,
                           window_cycles=cycles)) for _ in range(count)]

    def test_measured_window_discards_first(self) -> None:
        window = gate.measured_window(self._windows())
        self.assertEqual(window["frames"], 900)
        self.assertEqual(window["cycles"], 3 * 84_268_800)
        self.assertEqual(window["wall_ns"], 3 * 5_000_000_000)
        self.assertEqual(gate.window_verdict(window), "native")

    def test_boundary_is_exact(self) -> None:
        cases = ((168_537_600, 10_045_623_779, True),
                 (168_537_600, 10_045_623_780, False),
                 (168_537_600, 10_045_724_791, False))
        for cycles, wall_ns, native in cases:
            with self.subTest(cycles=cycles, wall_ns=wall_ns):
                self.assertEqual(gate.is_native(cycles, wall_ns), native)
                window = {"label": "measured", "frames": 900,
                          "cycles": cycles, "wall_ns": wall_ns}
                self.assertEqual(gate.window_verdict(window),
                                 "native" if native else "shortfall")

    def test_one_nanosecond_step_flips_the_verdict(self) -> None:
        self.assertEqual(gate.window_verdict(
            {"label": "measured", "frames": 900,
             "cycles": 168_537_600, "wall_ns": 10_045_623_779}), "native")
        self.assertEqual(gate.window_verdict(
            {"label": "measured", "frames": 900,
             "cycles": 168_537_600, "wall_ns": 10_045_623_780}), "shortfall")

    def test_display_string_never_decides(self) -> None:
        boundary = (168_537_600, 10_045_623_779)
        _, boundary_display, _ = gate.derive_rates(600, boundary[1])
        self.assertEqual(boundary_display, "59.728")
        self.assertTrue(gate.is_native(*boundary))
        slower = (168_537_600, 10_045_724_791)
        _, slower_display, _ = gate.derive_rates(600, slower[1])
        self.assertEqual(slower_display, "59.727")
        self.assertFalse(gate.is_native(*slower))
        # The one-nanosecond step displays the same string but fails exactly.
        one_ns = (168_537_600, 10_045_623_780)
        _, one_ns_display, _ = gate.derive_rates(600, one_ns[1])
        self.assertEqual(one_ns_display, boundary_display)
        self.assertFalse(gate.is_native(*one_ns))

    def test_three_windows_refused_as_short(self) -> None:
        with self.assertRaises(gate.KitError) as caught:
            gate.measured_window(self._windows(count=3))
        self.assertEqual(caught.exception.code, "unmeasured-short-session")

    def test_comparability_window_sums_two(self) -> None:
        window = gate.comparability_window(self._windows(count=2))
        self.assertEqual(window["frames"], 600)
        self.assertEqual(window["label"], "comparability")
        self.assertEqual(gate.window_verdict(window), "comparability")

    def test_comparability_requires_exactly_two(self) -> None:
        with self.assertRaises(gate.KitError) as caught:
            gate.comparability_window(self._windows(count=3))
        self.assertEqual(caught.exception.code, "unmeasured-short-session")

    def _audio_windows(self) -> List[Dict[str, Any]]:
        offered = (100, 200, 300, 400)
        return [gate.parse_telemetry_line(
            telemetry_line("window", frames=300, wall_ns=5_000_000_000,
                           offered=value, accepted=value, dropped=0))
                for value in offered]

    def test_parse_telemetry_line_returns_audio_counters(self) -> None:
        parsed = gate.parse_telemetry_line(
            telemetry_line("window", frames=300, offered=10, accepted=7,
                           dropped=2))
        self.assertEqual(parsed["audio_offered"], 10)
        self.assertEqual(parsed["audio_accepted"], 7)
        self.assertEqual(parsed["audio_shortfall"], 3)
        self.assertEqual(parsed["audio_dropped"], 2)
        self.assertEqual(parsed["audio_sink"], "batch")

    def test_measured_window_sums_audio_over_the_measured_windows(self) -> None:
        window = gate.measured_window(self._audio_windows())
        # The first 300-frame window is discarded, so the measured total is
        # windows 2-4 only and differs from the session total.
        self.assertEqual(window["audio_offered"], 900)
        self.assertEqual(window["audio_accepted"], 900)
        self.assertEqual(window["audio_shortfall"], 0)
        self.assertEqual(window["audio_dropped"], 0)
        self.assertEqual(window["audio_sink"], "batch")
        self.assertNotEqual(window["audio_offered"], 1000)

    def test_comparability_window_sums_audio_over_both_windows(self) -> None:
        window = gate.comparability_window(self._audio_windows()[:2])
        self.assertEqual(window["audio_offered"], 300)
        self.assertEqual(window["audio_accepted"], 300)
        self.assertEqual(window["audio_shortfall"], 0)
        self.assertEqual(window["audio_sink"], "batch")


class PacingTest(unittest.TestCase):
    def test_all_off_is_uncapped(self) -> None:
        self.assertEqual(
            gate.classify_pacing(gate.performance_options("pulse")),
            "uncapped")

    def test_audio_sync_is_audio_paced(self) -> None:
        options = gate.performance_options("pulse")
        options["audio_sync"] = "true"
        self.assertEqual(gate.classify_pacing(options), "audio-paced")

    def test_audio_rate_control_is_audio_paced(self) -> None:
        options = gate.performance_options("pulse")
        options["audio_rate_control"] = "true"
        self.assertEqual(gate.classify_pacing(options), "audio-paced")

    def test_video_vsync_is_vsync_paced(self) -> None:
        options = gate.performance_options("pulse")
        options["video_vsync"] = "true"
        self.assertEqual(gate.classify_pacing(options), "vsync-paced")

    def test_zero_and_zero_point_zero_are_the_same(self) -> None:
        options = gate.performance_options("pulse")
        for field in gate.PACING_ZERO_FIELDS:
            options[field] = 0.0
        self.assertEqual(gate.classify_pacing(options), "uncapped")
        options["fastforward_ratio"] = 2.0
        self.assertNotEqual(gate.classify_pacing(options), "uncapped")

    def test_digest_is_stable_and_sensitive(self) -> None:
        options = gate.performance_options("pulse")
        self.assertEqual(gate.pacing_options_digest(options),
                         gate.pacing_options_digest(dict(options)))
        self.assertNotEqual(
            gate.pacing_options_digest(options),
            gate.pacing_options_digest(gate.performance_options("null")))


class WorkloadIdentityTest(unittest.TestCase):
    def test_manifest_recomputes_the_pinned_id(self) -> None:
        self.assertEqual(gate.workload_identity(), EXPECTED_WORKLOAD_ID)
        self.assertRegex(gate.workload_identity(), r"^[0-9a-f]{64}$")

    def test_manifest_parses_in_key_order(self) -> None:
        values = gate.manifest_values()
        self.assertEqual(tuple(values), gate.MANIFEST_KEYS)

    def test_one_line_change_changes_the_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copied = Path(tmp) / "workload-manifest.txt"
            text = (ROOT / "contracts" / "workload-manifest.txt").read_text()
            copied.write_text(text.replace("frame_cycles=280896",
                                           "frame_cycles=280897"))
            with Patched(manifest_path=lambda: copied):
                self.assertNotEqual(gate.workload_identity(),
                                    EXPECTED_WORKLOAD_ID)

    def test_reordered_key_refused(self) -> None:
        lines = (ROOT / "contracts" / "workload-manifest.txt").read_text(
        ).splitlines()
        lines[0], lines[1] = lines[1], lines[0]
        with self.assertRaises(gate.KitError) as caught:
            gate.parse_manifest("\n".join(lines))
        self.assertEqual(caught.exception.code, "manifest-order")

    def test_duplicated_key_refused(self) -> None:
        text = (ROOT / "contracts" / "workload-manifest.txt").read_text()
        lines = text.splitlines()
        lines.insert(1, lines[0])
        with self.assertRaises(gate.KitError) as caught:
            gate.parse_manifest("\n".join(lines))
        self.assertEqual(caught.exception.code, "manifest-malformed")

    def test_missing_manifest_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_kit = Path(tmp) / "scripts" / "deck-qualification.py"
            with Patched(KIT_PATH=missing_kit):
                with self.assertRaises(gate.KitError) as caught:
                    gate.workload_identity()
        self.assertEqual(caught.exception.code, "manifest-missing")


def run_nonce(index: int) -> str:
    """A distinct 32-hex run nonce for a test block."""
    return "%032x" % (index + 1)


def combined_run(ratio: Fraction, workload_id: str = "workload",
                 pacing: str = "uncapped",
                 nonce: str = "0123456789abcdef0123456789abcdef",
                 window_verdict: str = "native",
                 measured_frames: int = 900) -> Dict[str, Any]:
    cycles = 168_537_600
    wall_ns = (cycles * 1_000_000_000 * ratio.denominator) // (
        gate.MASTER_CLOCK_HZ * ratio.numerator)
    return {"measured_cycles": cycles, "measured_wall_ns": wall_ns,
            "workload_id": workload_id, "pacing": pacing,
            "run_nonce": nonce, "window_verdict": window_verdict,
            "measured_frames": measured_frames}


class CombineTest(unittest.TestCase):
    def test_three_native(self) -> None:
        runs = [combined_run(Fraction(1, 1), nonce=run_nonce(index))
                for index in range(3)]
        self.assertEqual(gate.combine_runs(runs)["verdict"], "native")

    def test_native_within_one_percent(self) -> None:
        runs = [combined_run(Fraction(1, 1), nonce=run_nonce(0)),
                combined_run(Fraction(1, 1), nonce=run_nonce(1)),
                combined_run(Fraction(99, 100), nonce=run_nonce(2))]
        self.assertEqual(gate.combine_runs(runs)["verdict"],
                         "native within 1%")

    def test_shortfall(self) -> None:
        runs = [combined_run(Fraction(98, 100), nonce=run_nonce(index))
                for index in range(3)]
        self.assertEqual(gate.combine_runs(runs)["verdict"], "shortfall")

    def test_indeterminate(self) -> None:
        runs = [combined_run(Fraction(1, 1), nonce=run_nonce(0)),
                combined_run(Fraction(99, 100), nonce=run_nonce(1)),
                combined_run(Fraction(98, 100), nonce=run_nonce(2))]
        self.assertEqual(gate.combine_runs(runs)["verdict"], "indeterminate")

    def test_four_runs_refused(self) -> None:
        with self.assertRaises(gate.KitError) as caught:
            gate.combine_runs(
                [combined_run(Fraction(1, 1), nonce=run_nonce(index))
                 for index in range(4)])
        self.assertEqual(caught.exception.code, "runs-invalid")

    def test_changed_workload_id_refused(self) -> None:
        runs = [combined_run(Fraction(1, 1), "a", nonce=run_nonce(0)),
                combined_run(Fraction(1, 1), "b", nonce=run_nonce(1)),
                combined_run(Fraction(1, 1), "a", nonce=run_nonce(2))]
        with self.assertRaises(gate.KitError) as caught:
            gate.combine_runs(runs)
        self.assertEqual(caught.exception.code, "workload-id-mismatch")

    def test_non_uncapped_refused(self) -> None:
        runs = [combined_run(Fraction(1, 1), nonce=run_nonce(0)),
                combined_run(Fraction(1, 1), nonce=run_nonce(1)),
                combined_run(Fraction(1, 1), pacing="vsync-paced",
                             nonce=run_nonce(2))]
        with self.assertRaises(gate.KitError) as caught:
            gate.combine_runs(runs)
        self.assertEqual(caught.exception.code, "unmeasured-pacing")

    def test_comparability_run_refused(self) -> None:
        runs = [combined_run(Fraction(1, 1), nonce=run_nonce(index),
                             window_verdict="comparability",
                             measured_frames=gate.COMPARABILITY_FRAMES)
                for index in range(3)]
        with self.assertRaises(gate.KitError) as caught:
            gate.combine_runs(runs)
        self.assertEqual(caught.exception.code, "runs-invalid")

    def test_short_measured_window_refused(self) -> None:
        runs = [combined_run(Fraction(1, 1), nonce=run_nonce(index),
                             measured_frames=600)
                for index in range(3)]
        with self.assertRaises(gate.KitError) as caught:
            gate.combine_runs(runs)
        self.assertEqual(caught.exception.code, "runs-invalid")

    def test_duplicate_nonce_refused(self) -> None:
        runs = [combined_run(Fraction(1, 1), nonce=run_nonce(0))
                for _ in range(3)]
        with self.assertRaises(gate.KitError) as caught:
            gate.combine_runs(runs)
        self.assertEqual(caught.exception.code, "run-nonce-duplicate")


class CombineCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-combine-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.package, self.core, self.fixture, self.fixture_sha,
         self.core_sha) = make_package(self.tmp)

    def _write(self, name: str, **overrides: Any) -> Path:
        path = self.tmp / name
        path.write_text(result_block(self.package, **overrides))
        return path

    def test_combine_prints_one_block(self) -> None:
        paths = [self._write("run%d.txt" % index, run_nonce=run_nonce(index))
                 for index in range(3)]
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, out, err = run_gate(
                ["combine", "--run", str(paths[0]), "--run", str(paths[1]),
                 "--run", str(paths[2])])
        self.assertEqual(code, 0, err)
        self.assertIn("mode: combine", out)
        self.assertIn("verdict: native", out)
        lines = out.splitlines()
        start = lines.index(gate.SUMMARY_HEADER)
        end = lines.index(gate.SUMMARY_FOOTER)
        keys = [line.split(": ", 1)[0] for line in lines[start + 2:end]]
        self.assertEqual(tuple(keys), gate.COMBINED_SUMMARY_FIELDS)

    def test_two_runs_refused(self) -> None:
        paths = [self._write("run%d.txt" % index, run_nonce=run_nonce(index))
                 for index in range(2)]
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, _out, err = run_gate(
                ["combine", "--run", str(paths[0]),
                 "--run", str(paths[1])])
        self.assertEqual(code, 2)
        self.assertIn("runs-invalid", err)

    def test_changed_workload_id_refused(self) -> None:
        paths = [self._write("run%d.txt" % index, run_nonce=run_nonce(index))
                 for index in range(3)]
        old = next(line for line in paths[1].read_text().splitlines()
                   if line.startswith("workload_id: "))
        paths[1].write_text(paths[1].read_text().replace(
            old, "workload_id: %s" % ("0" * 64)))
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, _out, err = run_gate(
                ["combine", "--run", str(paths[0]), "--run", str(paths[1]),
                 "--run", str(paths[2])])
        self.assertEqual(code, 2)
        self.assertIn("workload-id-mismatch", err)

    def test_comparability_runs_refused(self) -> None:
        paths = [self._write("run%d.txt" % index, run_nonce=run_nonce(index),
                             measured_frames=gate.COMPARABILITY_FRAMES,
                             measured_cycles=(gate.COMPARABILITY_FRAMES *
                                              gate.FRAME_CYCLES),
                             window_verdict="comparability")
                 for index in range(3)]
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, out, err = run_gate(
                ["combine", "--run", str(paths[0]), "--run", str(paths[1]),
                 "--run", str(paths[2])])
        self.assertEqual(code, 2, err)
        self.assertIn("runs-invalid", err)
        self.assertNotIn("result: PASS", out)

    def test_duplicate_nonce_refused(self) -> None:
        paths = [self._write("run%d.txt" % index, run_nonce=run_nonce(0))
                 for index in range(3)]
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, _out, err = run_gate(
                ["combine", "--run", str(paths[0]), "--run", str(paths[1]),
                 "--run", str(paths[2])])
        self.assertEqual(code, 2)
        self.assertIn("run-nonce-duplicate", err)


def provisional_workload_id(fixture_sha256: str) -> str:
    """The retired Phase 73 inline builder, kept only as a refusal control."""
    lines = (
        "fixture_id=%s" % gate.PINNED_FIXTURE_ID,
        "fixture_sha256=%s" % fixture_sha256,
        "profile=%s" % gate.EXPECTED_PROFILE,
        "hle_services=%s" % ",".join(gate.EXPECTED_HLE_SERVICES),
        "schedule=%s" % gate.EXPECTED_SCHEDULE,
        "input_timeline_sha256=%s" % gate.EXPECTED_INPUT_TIMELINE_SHA256,
        "frame_cycles=%d" % gate.FRAME_CYCLES,
    )
    digest = hashlib.sha256()
    digest.update((gate.WORKLOAD_DOMAIN + "\n").encode("utf-8"))
    digest.update("\n".join(lines).encode("utf-8"))
    return digest.hexdigest()


class CompareCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-compare-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.package, self.core, self.fixture, self.fixture_sha,
         self.core_sha) = make_package(self.tmp)

    def _write(self, name: str, **overrides: Any) -> Path:
        path = self.tmp / name
        path.write_text(result_block(self.package, **overrides))
        return path

    def test_same_id_prints_the_shared_id(self) -> None:
        paths = [self._write("run%d.txt" % index, run_nonce=run_nonce(index))
                 for index in range(2)]
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, out, err = run_gate(
                ["compare", "--run", str(paths[0]), "--run", str(paths[1])])
        self.assertEqual(code, 0, err)
        self.assertIn("compared: workload_id=%s runs=2" % EXPECTED_WORKLOAD_ID,
                      out)

    def test_different_ids_refused(self) -> None:
        paths = [self._write("run%d.txt" % index, run_nonce=run_nonce(index))
                 for index in range(2)]
        changed = replace_field(paths[1].read_text(), "workload_id", "0" * 64)
        paths[1].write_text(changed)
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, out, err = run_gate(
                ["compare", "--run", str(paths[0]), "--run", str(paths[1])])
        self.assertEqual(code, 2)
        self.assertIn("workload-id-mismatch", err)
        self.assertNotIn("compared:", out)
        self.assertNotIn("result:", out)

    def test_one_block_refused(self) -> None:
        path = self._write("run0.txt", run_nonce=run_nonce(0))
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, _out, err = run_gate(["compare", "--run", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("arguments-invalid", err)

    def test_old_provisional_id_refused(self) -> None:
        paths = [self._write("run%d.txt" % index, run_nonce=run_nonce(index))
                 for index in range(2)]
        old = provisional_workload_id(self.fixture_sha)
        self.assertNotEqual(old, EXPECTED_WORKLOAD_ID)
        paths[1].write_text(replace_field(paths[1].read_text(),
                                          "workload_id", old))
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, out, err = run_gate(
                ["compare", "--run", str(paths[0]), "--run", str(paths[1])])
        self.assertEqual(code, 2)
        self.assertIn("workload-id-mismatch", err)
        self.assertNotIn("compared:", out)


class RehearseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-rehearse-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _rehearse(self, log: Path, *extra: str) -> Tuple[int, str, str]:
        argv = ["rehearse", "--log", str(log)] + list(extra)
        return run_gate(argv)

    def _block_values(self, out: str) -> Dict[str, str]:
        lines = out.splitlines()
        start = lines.index(gate.SUMMARY_HEADER)
        end = lines.index(gate.SUMMARY_FOOTER)
        block = lines[start + 1:end]
        self.assertEqual(block[0], "mode: rehearse")
        keys = [line.split(": ", 1)[0] for line in block[1:]]
        self.assertEqual(tuple(keys), gate.REHEARSAL_SUMMARY_FIELDS)
        return {line.split(": ", 1)[0]: line.split(": ", 1)[1]
                for line in block[1:]}

    def test_passing_log(self) -> None:
        log = write_log(self.tmp / "pass.log",
                        session=telemetry_line("session"))
        code, out, err = self._rehearse(log)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.count(gate.SUMMARY_HEADER), 1)
        values = self._block_values(out)
        self.assertEqual(values["result"], "REHEARSAL")
        self.assertEqual(values["session_source"], "log")
        self.assertEqual(values["guest_fps"], "60.000")
        self.assertEqual(values["realtime_ratio"], "1.005")

    def test_below_finish_line(self) -> None:
        log = write_log(self.tmp / "slow.log", session=telemetry_line(
            "session", wall_ns=11_000_000_000))
        code, out, err = self._rehearse(log)
        self.assertEqual(code, 0, err)
        values = self._block_values(out)
        self.assertEqual(values["guest_fps"], "54.545")

    def test_available_with_underruns(self) -> None:
        log = write_log(self.tmp / "underrun.log", session=telemetry_line(
            "session", underrun=3))
        code, out, err = self._rehearse(log)
        self.assertEqual(code, 0, err)
        values = self._block_values(out)
        self.assertEqual(values["audio_status"], "available")
        self.assertEqual(values["audio_underrun_likely"], "3")

    def test_unavailable_audio_is_unmeasured(self) -> None:
        log = write_log(self.tmp / "unavailable.log", session=telemetry_line(
            "session", audio_status="unavailable", underrun=None,
            occupancy=None))
        code, out, err = self._rehearse(log)
        self.assertEqual(code, 0, err)
        values = self._block_values(out)
        self.assertEqual(values["audio_status"], "unavailable")
        self.assertEqual(values["audio_underrun_likely"], "null")
        self.assertEqual(values["audio_occupancy_min"], "null")

    def test_missing_session_line_refused(self) -> None:
        log = write_log(self.tmp / "missing.log")
        code, _out, err = self._rehearse(log)
        self.assertEqual(code, 2)
        self.assertIn(gate.UNMEASURED_MISSING_SESSION, err)

    def test_malformed_field_refused(self) -> None:
        log = write_log(self.tmp / "malformed.log",
                        session=telemetry_line("session", fps_milli=1)
                        .replace("fps_milli=1", "fps_milli=abc"))
        code, _out, err = self._rehearse(log)
        self.assertEqual(code, 2)
        self.assertIn("telemetry-malformed", err)

    def test_fps_mismatch_refused(self) -> None:
        log = write_log(self.tmp / "fps.log", session=telemetry_line(
            "session", fps_milli=12345))
        code, _out, err = self._rehearse(log)
        self.assertEqual(code, 2)
        self.assertIn("fps-mismatch", err)

    def test_available_null_underrun_refused(self) -> None:
        log = write_log(self.tmp / "avail-null.log", session=telemetry_line(
            "session", audio_status="available", underrun=None))
        code, _out, err = self._rehearse(log)
        self.assertEqual(code, 2)
        self.assertIn("audio-status-inconsistent", err)

    def test_unavailable_numeric_underrun_refused(self) -> None:
        log = write_log(self.tmp / "unavail-num.log", session=telemetry_line(
            "session", audio_status="unavailable", underrun=0))
        code, _out, err = self._rehearse(log)
        self.assertEqual(code, 2)
        self.assertIn("audio-status-inconsistent", err)

    def test_block_file_matches_printed_block(self) -> None:
        log = write_log(self.tmp / "block.log",
                        session=telemetry_line("session"))
        block = self.tmp / "block.txt"
        code, out, err = self._rehearse(log, "--block", str(block))
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        start = lines.index(gate.SUMMARY_HEADER)
        end = lines.index(gate.SUMMARY_FOOTER)
        expected = "\n".join(lines[start:end + 1]) + "\n"
        self.assertEqual(block.read_text(), expected)

    def test_private_log_path_refused(self) -> None:
        private = self.tmp / "private"
        private.mkdir()
        log = write_log(private / "log.txt",
                        session=telemetry_line("session"))
        code, _out, err = self._rehearse(log)
        self.assertEqual(code, 2)
        self.assertIn("private-path", err)

    def test_private_package_path_refused(self) -> None:
        private = self.tmp / "private"
        private.mkdir()
        log = write_log(self.tmp / "private-package.log",
                        session=telemetry_line("session"))
        code, _out, err = self._rehearse(log, "--package", str(private))
        self.assertEqual(code, 2)
        self.assertIn("private-path", err)

    def test_rehearse_with_package_digests(self) -> None:
        package, _core, _fixture, _fixture_sha, _core_sha = make_package(
            self.tmp)
        log = write_log(self.tmp / "package.log",
                        session=telemetry_line("session"))
        code, out, err = self._rehearse(log, "--package", str(package))
        self.assertEqual(code, 0, err)
        values = self._block_values(out)
        sums = {}
        for line in (package / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ", 1)
            sums[name] = digest
        self.assertEqual(values["kit_sha256"], sums["deck-qualification.py"])
        self.assertEqual(values["core_sha256"], sums["gamebloke_libretro.so"])
        self.assertEqual(values["fixture_sha256"],
                         sums["rkanoid-fast-smoke.gba"])

    def test_rehearsal_block_cannot_be_validated(self) -> None:
        package, _core, _fixture, _fixture_sha, _core_sha = make_package(
            self.tmp)
        log = write_log(self.tmp / "rehearsal-block.log",
                        session=telemetry_line("session"))
        block = self.tmp / "rehearsal-block.txt"
        code, _out, err = self._rehearse(log, "--block", str(block))
        self.assertEqual(code, 0, err)
        code, _vout, verr = run_gate(
            ["validate-result", "--block", str(block), "--package",
             str(package)])
        self.assertEqual(code, 2)
        self.assertIn("result-mode-mismatch", verr)

    def test_synthesized_session_cannot_reach_the_verdict(self) -> None:
        session = gate.parse_telemetry_line(telemetry_line("session"))
        control = gate.session_fields(
            session, None, "k" * 64, "c" * 64, "0.3.0+test", "f" * 64,
            "1.19.0", "Jupiter", dict(FAST_HOST), 64, 600, "control",
            "windows", "uncapped", "null", None)
        self.assertEqual(control["session_source"], "windows")
        for key in ("window_verdict", "pacing", "measured_frames",
                    "measured_cycles", "measured_wall_ns", "window_ratio",
                    "decision_rule", "input_timeline_sha256",
                    "qualification"):
            self.assertNotIn(key, control)
        with self.assertRaises(gate.KitError) as caught:
            gate.session_fields(
                session, None, "k" * 64, "c" * 64, "0.3.0+test", "f" * 64,
                "1.19.0", "Jupiter", dict(FAST_HOST), 64, 600,
                "qualification", "windows", "uncapped", "pulse", None)
        self.assertEqual(caught.exception.code, "unmeasured-session-source")


class HostConditionTest(unittest.TestCase):
    """The measured host probes, the idle verdict, and the fixed precision."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-host-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _write(self, relative: str, text: str) -> Path:
        path = self.tmp / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_idle_boundary_passes_and_above_fails(self) -> None:
        self.assertEqual(gate.idle_verdict(5.0, 1.0, 0.25), "measured")
        for psi, load, wall in ((5.01, 1.0, 0.25), (5.0, 1.001, 0.25),
                                (5.0, 1.0, 0.251)):
            self.assertEqual(gate.idle_verdict(psi, load, wall),
                             "unmeasured-host-contended")

    def test_psi_absence_is_unavailable_not_zero(self) -> None:
        self.assertIsNone(gate.read_psi_cpu(self.tmp))
        host = gate.host_condition(root=self.tmp, samples=[])
        self.assertEqual(host["psi_cpu_some_avg10"], "unavailable")
        self.assertIsNone(host["_psi_raw"])

    def test_psi_missing_some_line_is_none(self) -> None:
        self._write("proc/pressure/cpu", "full avg10=9.00 avg60=9.00\n")
        self.assertIsNone(gate.read_psi_cpu(self.tmp))

    def test_psi_malformed_value_is_none(self) -> None:
        self._write("proc/pressure/cpu", "some avg10=abc avg60=1.00\n")
        self.assertIsNone(gate.read_psi_cpu(self.tmp))

    def test_psi_present_value_formats_two_decimals(self) -> None:
        self._write("proc/pressure/cpu",
                    "some avg10=1.239 avg60=1.00 avg300=1.00\n")
        self.assertEqual(gate.read_psi_cpu(self.tmp), 1.239)
        host = gate.host_condition(root=self.tmp, samples=[0.1] * 5)
        self.assertEqual(host["psi_cpu_some_avg10"], "1.24")

    def test_missing_host_os_release_is_unavailable(self) -> None:
        values = gate.host_os_release(self.tmp / "run/host/os-release")
        self.assertEqual(values["host_os_id"], "unavailable")
        self.assertEqual(values["host_os_version"], "unavailable")

    def test_host_os_release_reads_host_file(self) -> None:
        path = self._write("run/host/os-release",
                           'ID=steamos\nVERSION_ID="3.5.0"\n')
        values = gate.host_os_release(path)
        self.assertEqual(values["host_os_id"], "steamos")
        self.assertEqual(values["host_os_version"], "3.5.0")

    def test_empty_power_supply_is_unknown(self) -> None:
        (self.tmp / "sys/class/power_supply").mkdir(parents=True)
        self.assertEqual(gate.power_source(self.tmp), "unknown")

    def test_power_supply_reads_ac_and_battery(self) -> None:
        self._write("sys/class/power_supply/AC/type", "Mains\n")
        self._write("sys/class/power_supply/AC/online", "1\n")
        self.assertEqual(gate.power_source(self.tmp), "ac")
        self._write("sys/class/power_supply/AC/online", "0\n")
        self._write("sys/class/power_supply/BAT0/type", "Battery\n")
        self.assertEqual(gate.power_source(self.tmp), "battery")

    def test_refresh_absent_is_unavailable(self) -> None:
        self.assertEqual(gate.refresh_hz("[INFO] no monitor line"),
                         "unavailable")
        self.assertEqual(
            gate.refresh_hz("[Video] Average monitor Hz: 59.94"), "59.94")

    def test_empty_sample_list_records_unavailable_not_zero(self) -> None:
        host = gate.host_condition(root=self.tmp, samples=[])
        for key in ("load_norm_min", "load_norm_median", "load_norm_max",
                    "load_norm_spread"):
            self.assertEqual(host[key], "unavailable")
        self.assertIsNone(host["_load_max_raw"])

    def test_load_samples_discards_the_first(self) -> None:
        with unittest.mock.patch.object(
                gate.os, "getloadavg",
                side_effect=[(1, 0, 0), (2, 0, 0), (3, 0, 0),
                             (4, 0, 0), (5, 0, 0), (6, 0, 0)]), \
                unittest.mock.patch.object(
                    gate.os, "cpu_count", return_value=2), \
                unittest.mock.patch.object(gate.time, "sleep") as sleep:
            samples = gate.host_load_samples()
        self.assertEqual(samples, [1.0, 1.5, 2.0, 2.5, 3.0])
        self.assertEqual(sleep.call_count, 5)

    def test_precision_compares_the_raw_sample(self) -> None:
        self.assertEqual("%.3f" % 1.0004, "1.000")
        self.assertEqual(gate.idle_verdict(0.0, 1.0004, 0.1),
                         "unmeasured-host-contended")
        self.assertEqual("%.3f" % 0.2504, "0.250")
        self.assertEqual(gate.idle_verdict(0.0, 0.5, 0.2504),
                         "unmeasured-host-contended")

    def test_load_strings_keep_three_decimals(self) -> None:
        host = gate.host_condition(root=self.tmp, samples=[0.1234] * 5)
        for key in ("load_norm_min", "load_norm_median", "load_norm_max",
                    "load_norm_spread"):
            self.assertRegex(host[key], r"^[0-9]+\.[0-9]{3}$")
        self.assertEqual(host["load_norm_max"], "0.123")

    def _write_powerprofilesctl(self, value: str) -> Path:
        command = self.tmp / "bin" / "powerprofilesctl"
        command.parent.mkdir(parents=True, exist_ok=True)
        command.write_text("#!/bin/sh\nprintf '%s\\n'\n" % value)
        command.chmod(0o755)
        return command

    def test_scaling_probes_present_round_trip(self) -> None:
        self._write(
            "sys/devices/system/cpu/cpu0/cpufreq/scaling_governor",
            "schedutil\n")
        self._write(
            "sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq",
            "1600000\n")
        command = self._write_powerprofilesctl("performance")
        host = gate.host_record(
            samples=[], root=self.tmp, powerprofilesctl=str(command))
        self.assertEqual(host["scaling_governor"], "schedutil")
        self.assertEqual(host["scaling_cur_freq_mhz"], "1600")
        self.assertEqual(host["power_profile"], "performance")

    def test_scaling_probes_absent_are_unavailable_not_zero(self) -> None:
        host = gate.host_record(
            samples=[], root=self.tmp, powerprofilesctl=str(
                self.tmp / "bin" / "absent-powerprofilesctl"))
        for key in ("scaling_governor", "scaling_cur_freq_mhz",
                    "power_profile"):
            self.assertEqual(host[key], "unavailable")
            self.assertNotEqual(host[key], "0")

    def test_scaling_cur_freq_malformed_is_unavailable(self) -> None:
        self._write(
            "sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "abc\n")
        self.assertEqual(gate.read_scaling_cur_freq_mhz(self.tmp),
                         "unavailable")

    def test_idle_thresholds_match_module_constants(self) -> None:
        # The thresholds are pinned here so a change to the raw-comparison
        # constants fails this gate rather than silently moving the bar.
        self.assertEqual(gate.IDLE_PSI_MAX, 5.0)
        self.assertEqual(gate.IDLE_LOAD_MAX, 1.0)
        self.assertEqual(gate.IDLE_KIT_CPU_WALL_MAX, 0.25)
        self.assertEqual(
            gate.idle_verdict(gate.IDLE_PSI_MAX, gate.IDLE_LOAD_MAX,
                              gate.IDLE_KIT_CPU_WALL_MAX),
            "measured")
        self.assertEqual(
            gate.idle_verdict(gate.IDLE_PSI_MAX + 0.001,
                              gate.IDLE_LOAD_MAX,
                              gate.IDLE_KIT_CPU_WALL_MAX),
            "unmeasured-host-contended")
        self.assertEqual(
            gate.idle_verdict(gate.IDLE_PSI_MAX,
                              gate.IDLE_LOAD_MAX + 0.001,
                              gate.IDLE_KIT_CPU_WALL_MAX),
            "unmeasured-host-contended")
        self.assertEqual(
            gate.idle_verdict(gate.IDLE_PSI_MAX, gate.IDLE_LOAD_MAX,
                              gate.IDLE_KIT_CPU_WALL_MAX + 0.001),
            "unmeasured-host-contended")


NONCE = "0123456789abcdef0123456789abcdef"
QUALIFICATION_WINDOW = {
    "label": "measured",
    "frames": 900,
    "cycles": 900 * gate.FRAME_CYCLES,
    "wall_ns": 15_000_000_000,
    "audio_sink": "batch",
    "audio_offered": 3000,
    "audio_accepted": 3000,
    "audio_shortfall": 0,
    "audio_dropped": 0,
}


class SessionBindingTest(unittest.TestCase):
    """The qualification branch refuses each observed-versus-expected mismatch."""

    def _session(self, **overrides: Any) -> Dict[str, Any]:
        session = gate.parse_telemetry_line(telemetry_line(
            "session", frames=1200, wall_ns=20_000_000_000,
            input_timeline_sha256=gate.EXPECTED_INPUT_TIMELINE_SHA256,
            qualification="canonical-v1",
            build_id=gate.manifest_values()["build_id"],
            rom_sha256="f" * 64, hle_mask=gate.expected_hle_mask(),
            run_nonce=NONCE, guest_cycles=1200 * gate.FRAME_CYCLES,
            guest_instructions=1000000, semantic_digest="d" * 64))
        session.update(overrides)
        return session

    def _qualify(self, session: Dict[str, Any],
                 run_nonce: Optional[str] = NONCE,
                 core_version: Optional[str] = None) -> Dict[str, Any]:
        if core_version is None:
            core_version = gate.manifest_values()["build_id"]
        return gate.session_fields(
            session, dict(QUALIFICATION_WINDOW), "k" * 64, "c" * 64,
            core_version, "f" * 64, "1.19.0", "Jupiter", dict(FAST_HOST), 64,
            600, "qualification", "core", "uncapped", "pulse", run_nonce)

    def _assert_refused(self, session: Dict[str, Any], code: str,
                        run_nonce: Optional[str] = NONCE,
                        core_version: Optional[str] = None) -> None:
        with self.assertRaises(gate.KitError) as caught:
            self._qualify(session, run_nonce, core_version)
        self.assertEqual(caught.exception.code, code)

    def test_binding_fields_reach_the_summary(self) -> None:
        fields = self._qualify(self._session())
        self.assertEqual(fields["build_id"],
                         gate.manifest_values()["build_id"])
        self.assertEqual(fields["rom_sha256"], "f" * 64)
        self.assertEqual(fields["hle_mask"], gate.expected_hle_mask())
        self.assertEqual(fields["guest_cycles"], 1200 * gate.FRAME_CYCLES)
        self.assertEqual(fields["guest_instructions"], 1000000)
        self.assertEqual(fields["semantic_digest"], "d" * 64)

    def test_build_id_mismatch_refused(self) -> None:
        self._assert_refused(self._session(build_id="other-build"),
                             "build-id-mismatch")

    def test_build_id_equal_to_core_version_but_not_manifest_refused(self) -> None:
        # The module's self-reported version is not enough: the session must
        # bind to the canonical manifest build id.
        manifest_id = gate.manifest_values()["build_id"]
        self.assertNotEqual("0.3.0+test", manifest_id)
        self._assert_refused(self._session(build_id="0.3.0+test"),
                             "build-id-mismatch", core_version="0.3.0+test")

    def test_build_id_different_compiler_suffix_accepted(self) -> None:
        # A Deck core built by the Linux lane reports the same source revision
        # with a different compiler fingerprint suffix; it is accepted and
        # recorded beside the source-only workload_id.
        manifest_id = gate.manifest_values()["build_id"]
        revision = gate.build_id_revision(manifest_id)
        linux_style = "0.3.0+g%s.sffffffffffff" % revision
        fields = self._qualify(self._session(build_id=linux_style),
                               core_version=linux_style)
        self.assertEqual(fields["build_id"], linux_style)
        self.assertEqual(fields["workload_id"], gate.workload_identity())

    def test_build_id_different_source_revision_refused(self) -> None:
        self._assert_refused(
            self._session(build_id="0.3.0+g000000000000.s0123456789ab"),
            "build-id-mismatch")

    def test_rom_digest_mismatch_refused(self) -> None:
        self._assert_refused(self._session(rom_sha256="e" * 64),
                             "rom-digest-mismatch")

    def test_hle_mask_mismatch_refused(self) -> None:
        self._assert_refused(self._session(hle_mask=0), "hle-mask-mismatch")

    def test_nonce_mismatch_refused(self) -> None:
        self._assert_refused(self._session(), "nonce-mismatch",
                             run_nonce="f" * 32)

    def test_missing_guest_cycles_refused(self) -> None:
        self._assert_refused(self._session(guest_cycles=None),
                             "guest-work-inconsistent")

    def test_guest_cycles_out_of_range_refused(self) -> None:
        self._assert_refused(self._session(guest_cycles=1),
                             "guest-work-inconsistent")

    def test_guest_instructions_above_cycles_refused(self) -> None:
        self._assert_refused(
            self._session(guest_instructions=1200 * gate.FRAME_CYCLES + 1),
            "guest-work-inconsistent")

    def test_missing_semantic_digest_refused(self) -> None:
        self._assert_refused(self._session(semantic_digest=None),
                             "semantic-digest-missing")


CANONICAL_EVENTS = ("0 0", "1404480 8", "2247168 1", "2808960 16", "3360672 0")
CANONICAL_SCRIPT = "\n".join(CANONICAL_EVENTS) + "\n"
CANONICAL_SCRIPT_SHA = sha256_bytes(CANONICAL_SCRIPT.encode("utf-8"))


def canonical_event_digest() -> str:
    """Mirror gbl_runner_input_timeline_digest (runner/run.c)."""
    digest = hashlib.sha256()
    digest.update(b"gamebloke-input-timeline-1")
    for event in CANONICAL_EVENTS:
        cycle, mask = (int(part) for part in event.split())
        digest.update(struct.pack("<QH", cycle, mask))
    return digest.hexdigest()


CANONICAL_EVENT_SHA = canonical_event_digest()


def write_headless_runner(directory: Path, fixture_sha: str,
                          cycles: int = 168537600,
                          budget_cycles: int = 168537600,
                          instructions: int = 19000000,
                          frame_epoch: int = 599,
                          frame_state: str = "valid",
                          null_frame_epoch: bool = False,
                          semantic_state: str = "absent",
                          termination: str = "timeout",
                          sleep: float = 0.01,
                          marker: Optional[Path] = None,
                          status: str = "TIMEOUT",
                          reason: str = "cycle-budget",
                          bios_provider: str = "none",
                          profile_version: int = 16,
                          timeline_sha: Optional[str] = None,
                          measured_cycles: Optional[int] = None,
                          measured_wall_ns: Optional[int] = None,
                          warmup_frames: Optional[int] = None,
                          payload: Optional[str] = None) -> Path:
    marker_code = ""
    if marker is not None:
        marker_code = "open(%r, 'w').write('launched')\n" % str(marker)
    document = {
        "schema": "gamebloke.result/1",
        "status": status,
        "reason": reason,
        "termination": termination,
        "fixture": {"ran": True, "rom_sha256": fixture_sha},
        "phase10": {"frame": {
                        "state": frame_state,
                        "epoch": None if null_frame_epoch
                        else str(frame_epoch)},
                    "raster": {"frame_epoch": str(frame_epoch)},
                    "profile_version": profile_version},
        "semantic": {"state": semantic_state, "case_id": "0"},
        "time": {"cycles": str(cycles), "budget_cycles": str(budget_cycles),
                 "instructions": str(instructions),
                 "bus_cycles": "1", "internal_cycles": "1",
                 "wait_cycles": "1"},
        "claim": {"bios_provider": bios_provider,
                  "input_timeline": {
                      "kind": "script",
                      "sha256": timeline_sha or CANONICAL_EVENT_SHA}},
    }
    if measured_cycles is not None:
        document["time"]["measured_cycles"] = str(measured_cycles)
    if measured_wall_ns is not None:
        document["time"]["measured_wall_ns"] = str(measured_wall_ns)
    if warmup_frames is not None:
        document["time"]["warmup_frames"] = str(warmup_frames)
    text = payload if payload is not None else json.dumps(document)
    script = directory / "headless-runner.py"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import sys, time\n"
        "time.sleep(%r)\n" % sleep +
        marker_code +
        "sys.stdout.write(%r)\n" % text +
        "sys.stdout.flush()\n")
    script.chmod(0o755)
    return script


def headless_argv(tmp: Path, runner: Path, build: Path, fixture: Path,
                  profile: Path, work: Path, output: Path,
                  runs: int = 1, frames: int = 600,
                  time_bound: int = 30,
                  measure_after_frames: Optional[int] = None) -> List[str]:
    argv = ["headless", "--runner", str(runner), "--build-dir", str(build),
            "--fixture", str(fixture), "--profile", str(profile),
            "--frames", str(frames), "--runs", str(runs),
            "--work", str(work), "--output", str(output),
            "--time-bound", str(time_bound)]
    if measure_after_frames is not None:
        argv.extend(["--measure-after-frames", str(measure_after_frames)])
    return argv


class HeadlessTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-headless-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _inputs(self, **stub: Any) -> Dict[str, Any]:
        fixture = self.tmp / "fixture.bin"
        fixture.write_bytes(b"fixture bytes")
        fixture_sha = sha256_file(fixture)
        runner = write_headless_runner(self.tmp, fixture_sha, **stub)
        build = write_build_dir(self.tmp / "build")
        profile = ROOT / "profiles" / "agb.json"
        work = self.tmp / "work"
        output = self.tmp / "receipt.json"
        return {"fixture": fixture, "fixture_sha": fixture_sha,
                "runner": runner, "build": build, "profile": profile,
                "work": work, "output": output}

    def _run(self, inputs: Dict[str, Any], **kwargs: Any) -> Tuple[int, str, str]:
        return run_gate(headless_argv(
            self.tmp, inputs["runner"], inputs["build"], inputs["fixture"],
            inputs["profile"], inputs["work"], inputs["output"], **kwargs))

    def test_valid_receipt_and_summary(self) -> None:
        inputs = self._inputs(marker=self.tmp / "launched")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.count(gate.SUMMARY_HEADER), 1)
        self.assertIn("mode: headless", out)
        self.assertIn("result: PASS", out)
        self.assertIn("fixture_id: rkanoid-fast-smoke", out)
        self.assertIn("fixture_sha256: %s" % inputs["fixture_sha"], out)
        self.assertIn("profile: profiles/agb.json", out)
        self.assertTrue((self.tmp / "launched").exists())
        receipt = json.loads(inputs["output"].read_text())
        self.assertEqual(receipt["schema"], "gamebloke.phase72-headroom/1")
        self.assertEqual(receipt["status"], "measured")
        self.assertEqual(len(receipt["runs"]), 1)
        run = receipt["runs"][0]
        for key in ("elapsed_ns", "cycles", "instructions", "frame_epoch",
                    "semantic_state", "termination", "guest_fps",
                    "realtime_ratio"):
            self.assertIn(key, run)
        self.assertGreater(run["elapsed_ns"], 0)
        self.assertEqual(receipt["binding"]["fixture"]["sha256"],
                         inputs["fixture_sha"])
        self.assertEqual(receipt["binding"]["profile"]["profile"],
                         "profiles/agb.json")
        self.assertTrue(receipt["binding"]["host"]["machine"])
        self.assertEqual(receipt["binding"]["schedule"]["label"],
                         "start=5:3,a=8:2,right=10:2")
        self.assertIn("input_script", receipt["binding"])
        self.assertIsNone(receipt["error"])
        partial = json.loads((inputs["work"] / "headless.json").read_text())
        self.assertEqual(partial["result"], "pass")

    def test_input_script_is_canonical(self) -> None:
        inputs = self._inputs()
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, _out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 0, err)
        script = inputs["work"] / "input-script.txt"
        self.assertEqual(script.read_text(), CANONICAL_SCRIPT)
        self.assertEqual(sha256_file(script), CANONICAL_SCRIPT_SHA)
        receipt = json.loads(inputs["output"].read_text())
        schedule = receipt["binding"]["schedule"]
        self.assertEqual(schedule["events"], list(CANONICAL_EVENTS))
        self.assertEqual(schedule["digest"], CANONICAL_SCRIPT_SHA)
        self.assertEqual(receipt["binding"]["input_script"]["sha256"],
                         CANONICAL_SCRIPT_SHA)

    def test_event_digest_matches_the_real_runner(self) -> None:
        # The real runner reported this digest for the pinned events; the
        # script-file digest is a different value, so a comparison against the
        # file digest would refuse every real run.
        self.assertEqual(
            gate.headroom_event_digest(),
            "a7a83f87f4ed4e022ed063056f746d28b0e2fc81426ad3e27ef78be644735e30")
        self.assertNotEqual(gate.headroom_event_digest(),
                            gate.headroom_events_sha256())

    def test_timeline_file_digest_refused(self) -> None:
        inputs = self._inputs(timeline_sha=CANONICAL_SCRIPT_SHA)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("reason: input-script-mismatch", out)
        self.assertIn("input-script-mismatch", err)
        self.assertFalse(inputs["output"].exists())

    def test_unbounded_raster_epoch_refused(self) -> None:
        # A digit string beyond the bounded grammar must refuse, not raise
        # Python's int-conversion ValueError.
        inputs = self._inputs(frame_epoch=10 ** 20)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("reason: headless-malformed", out)
        self.assertIn("headless-malformed", err)
        self.assertFalse(inputs["output"].exists())

    def test_missing_script_timeline_refused(self) -> None:
        # A runner that reports no script timeline must not produce a receipt
        # asserting the canonical schedule.
        inputs = self._inputs()
        document = {
            "schema": "gamebloke.result/1",
            "status": "TIMEOUT",
            "reason": "cycle-budget",
            "termination": "timeout",
            "fixture": {"ran": True, "rom_sha256": inputs["fixture_sha"]},
            "phase10": {"frame": {"state": "valid", "epoch": "599"},
                        "raster": {"frame_epoch": "599"},
                        "profile_version": 16},
            "semantic": {"state": "absent", "case_id": "0"},
            "time": {"cycles": "168537600", "budget_cycles": "168537600",
                     "instructions": "19000000", "bus_cycles": "1",
                     "internal_cycles": "1", "wait_cycles": "1"},
            "claim": {"bios_provider": "none",
                      "input_timeline": {"kind": "none"}},
        }
        inputs["runner"] = write_headless_runner(
            self.tmp, inputs["fixture_sha"], payload=json.dumps(document))
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("reason: input-script-mismatch", out)
        self.assertIn("input-script-mismatch", err)
        self.assertFalse(inputs["output"].exists())

    def test_incomplete_capture_at_frame_boundary_accepted(self) -> None:
        # A run that ends exactly on the budget reports a null capture-state
        # epoch; the raster epoch is still present and proves the workload.
        inputs = self._inputs(frame_state="incomplete",
                              null_frame_epoch=True,
                              cycles=168537600, budget_cycles=168537600)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 0, err)
        receipt = json.loads(inputs["output"].read_text())
        self.assertEqual(receipt["runs"][0]["frame_epoch"], 599)

    def test_incomplete_capture_before_budget_refused(self) -> None:
        inputs = self._inputs(frame_state="incomplete",
                              null_frame_epoch=True,
                              cycles=1000, budget_cycles=168537600)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("reason: headless-refused", out)
        self.assertIn("headless-refused", err)
        self.assertFalse(inputs["output"].exists())

    def test_stop_refused_writes_no_receipt(self) -> None:
        inputs = self._inputs(status="STOP", reason="named-stop",
                              marker=self.tmp / "launched")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("result: REFUSED", out)
        self.assertTrue((self.tmp / "launched").exists())
        self.assertFalse(inputs["output"].exists())
        self.assertIn("refused", err)

    def test_malformed_result_refused(self) -> None:
        inputs = self._inputs(payload="not json")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("result: REFUSED", out)
        self.assertFalse(inputs["output"].exists())

    def test_fixture_digest_mismatch_refuses_before_launch(self) -> None:
        inputs = self._inputs(marker=self.tmp / "launched")
        with Patched(PINNED_FIXTURE_SHA256="0" * 64):
            code, out, _err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("reason: fixture-digest-mismatch", out)
        self.assertFalse((self.tmp / "launched").exists())
        self.assertFalse(inputs["output"].exists())

    def test_non_default_frames_refused_before_launch(self) -> None:
        inputs = self._inputs(marker=self.tmp / "launched")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = self._run(inputs, runs=1, frames=300)
        self.assertEqual(code, 2)
        self.assertIn("reason: frames-invalid", out)
        self.assertFalse((self.tmp / "launched").exists())
        self.assertFalse(inputs["output"].exists())

    def test_profile_load_failure_refuses_before_launch(self) -> None:
        inputs = self._inputs(marker=self.tmp / "launched")
        bad = write_profile(self.tmp, id="")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = run_gate(headless_argv(
                self.tmp, inputs["runner"], inputs["build"],
                inputs["fixture"], bad, inputs["work"], inputs["output"],
                runs=1))
        self.assertEqual(code, 2)
        self.assertIn("reason: profile-malformed", out)
        self.assertFalse((self.tmp / "launched").exists())
        self.assertFalse(inputs["output"].exists())

    def test_reported_profile_mismatch_refused(self) -> None:
        inputs = self._inputs(bios_provider="hle:cpuset,halt")
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("result: REFUSED", out)
        self.assertIn("profile-binding-mismatch", err)
        self.assertFalse(inputs["output"].exists())

    def test_short_cycle_budget_refused(self) -> None:
        inputs = self._inputs(budget_cycles=100)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("result: REFUSED", out)
        self.assertIn("frame-budget-mismatch", err)
        self.assertFalse(inputs["output"].exists())

    def test_inconsistent_frame_epoch_refused(self) -> None:
        inputs = self._inputs(frame_epoch=0)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 2)
        self.assertIn("result: REFUSED", out)
        self.assertIn("frame-epoch-mismatch", err)
        self.assertFalse(inputs["output"].exists())

    def test_claim_ceiling_keys(self) -> None:
        inputs = self._inputs()
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, _out, err = self._run(inputs, runs=1)
        self.assertEqual(code, 0, err)
        receipt = json.loads(inputs["output"].read_text())
        ceiling = receipt["ceiling"]
        self.assertIsNone(ceiling["threshold"])
        self.assertIsNone(ceiling["speed_verdict"])
        for key in ("real_time_claim", "audio_quality_claim",
                    "presentation_claim", "compatibility_claim"):
            self.assertIs(ceiling[key], False)
        for key in ("threshold", "speed_verdict", "real_time",
                    "real_time_claim", "audio_quality", "audio_quality_claim",
                    "presentation", "presentation_claim", "compatibility",
                    "compatibility_claim"):
            self.assertNotIn(key, receipt)
        ids = {item["id"] for item in receipt["not_measured"]}
        self.assertEqual(ids, {"deck", "other-hosts", "commercial-titles",
                               "audio-content", "subjective-playability",
                               "no-speed-verdict"})


class HeadroomValidateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-headroom-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        fixture = self.tmp / "fixture.bin"
        fixture.write_bytes(b"fixture bytes")
        self.fixture_sha = sha256_file(fixture)
        runner = write_headless_runner(self.tmp, self.fixture_sha)
        build = write_build_dir(self.tmp / "build")
        profile = ROOT / "profiles" / "agb.json"
        self.work = self.tmp / "work"
        self.output = self.tmp / "receipt.json"
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, _out, err = run_gate(headless_argv(
                self.tmp, runner, build, fixture, profile, self.work,
                self.output, runs=3))
        self.assertEqual(code, 0, err)
        self.receipt = json.loads(self.output.read_text())

    def _validate(self, receipt: Dict[str, Any]) -> Tuple[int, str, str]:
        path = self.tmp / "mutated.json"
        path.write_text(json.dumps(receipt))
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            return run_gate(["validate-headroom", "--receipt", str(path)])

    def _mutated(self) -> Dict[str, Any]:
        return json.loads(json.dumps(self.receipt))

    def test_valid_receipt_accepted(self) -> None:
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, out, err = run_gate(
                ["validate-headroom", "--receipt", str(self.output)])
        self.assertEqual(code, 0, err)
        self.assertIn("headroom: valid", out)

    def test_missing_build_binding_refused(self) -> None:
        receipt = self._mutated()
        del receipt["binding"]["build"]
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("receipt-malformed", err)

    def test_changed_fixture_digest_refused(self) -> None:
        receipt = self._mutated()
        receipt["binding"]["fixture"]["sha256"] = "0" * 64
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("fixture-digest-mismatch", err)

    def test_changed_profile_version_refused(self) -> None:
        receipt = self._mutated()
        receipt["binding"]["profile"]["profile_version"] += 1
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("profile-binding-mismatch", err)

    def test_changed_input_script_digest_refused(self) -> None:
        receipt = self._mutated()
        receipt["binding"]["input_script"]["sha256"] = "0" * 64
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("input-script-mismatch", err)

    def test_changed_reported_binding_refused(self) -> None:
        receipt = self._mutated()
        receipt["runs"][0]["reported_bios_provider"] = "hle:cpuset"
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("profile-binding-mismatch", err)

    def test_short_observed_budget_refused(self) -> None:
        receipt = self._mutated()
        receipt["runs"][0]["budget_cycles"] = 100
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("frame-budget-mismatch", err)

    def test_inconsistent_frame_epoch_refused(self) -> None:
        receipt = self._mutated()
        receipt["runs"][0]["frame_epoch"] = 0
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("frame-epoch-mismatch", err)

    def test_negative_guest_work_refused(self) -> None:
        for key, value in (("instructions", -5), ("frame_epoch", -1)):
            receipt = self._mutated()
            receipt["runs"][0][key] = value
            code, _out, err = self._validate(receipt)
            self.assertEqual(code, 2, key)
            self.assertEqual(err.count("refused"), 1, key)
            self.assertIn("run-malformed", err, key)

    def test_huge_integer_refused_without_traceback(self) -> None:
        receipt = self._mutated()
        receipt["runs"][0]["cycles"] = 10 ** 400
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("receipt-malformed", err)
        self.assertNotIn("Traceback", err)

    def test_run_disagreement_refused(self) -> None:
        receipt = self._mutated()
        receipt["runs"][1]["semantic_state"] = "different"
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("run-disagreement", err)

    def test_recomputed_stat_mismatch_refused(self) -> None:
        receipt = self._mutated()
        receipt["stats"]["guest_fps"]["max"] += 1.0
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("stat-mismatch", err)

    def test_inconsistent_meets_finish_line_refused(self) -> None:
        receipt = self._mutated()
        receipt["headroom"]["meets_finish_line"] = \
            not receipt["headroom"]["meets_finish_line"]
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("headroom-mismatch", err)

    def test_claim_key_refused(self) -> None:
        receipt = self._mutated()
        receipt["speed_verdict"] = "fast"
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("receipt-claim-violated", err)

    def test_private_path_refused(self) -> None:
        receipt = self._mutated()
        receipt["binding"]["host"]["system"] = "private/host"
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("receipt-path-escape", err)

    def test_non_v1_schema_refused(self) -> None:
        receipt = self._mutated()
        receipt["schema"] = "gamebloke.phase72-headroom/2"
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertEqual(err.count("refused"), 1)
        self.assertIn("receipt-schema-mismatch", err)

    def test_private_receipt_path_refused(self) -> None:
        private = self.tmp / "private"
        private.mkdir()
        path = private / "receipt.json"
        path.write_text(json.dumps(self.receipt))
        code, _out, err = run_gate(
            ["validate-headroom", "--receipt", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("private-path", err)

    def test_different_load_condition_accepted(self) -> None:
        receipt = self._mutated()
        receipt["binding"]["load_condition"] = (
            "loaded host; one concurrent build was running")
        code, out, err = self._validate(receipt)
        self.assertEqual(code, 0, err)
        self.assertIn("headroom: valid", out)

    def test_empty_load_condition_refused(self) -> None:
        receipt = self._mutated()
        receipt["binding"]["load_condition"] = ""
        code, _out, err = self._validate(receipt)
        self.assertEqual(code, 2)
        self.assertIn("receipt-malformed", err)


DECK_FRAMES = 960
DECK_DISCARD = 60
DECK_BUDGET = DECK_FRAMES * 280896
# 75,497,472 cycles over 5e9 ns is exactly 0.9 against the 16,777,216 Hz clock.
DECK_MEASURED_CYCLES = 75_497_472
DECK_MEASURED_WALL_NS = 5_000_000_000


def deck_headless_argv(tmp: Path, runner: Path, fixture: Path, work: Path,
                       output: Path, runs: int = 3,
                       measure_after_frames: Optional[int] = DECK_DISCARD,
                       build: Optional[Path] = None,
                       profile: Optional[Path] = None,
                       build_binding: Optional[Path] = None,
                       profile_binding: Optional[Path] = None,
                       time_bound: int = 30) -> List[str]:
    argv = ["headless", "--runner", str(runner), "--fixture", str(fixture),
            "--frames", str(DECK_FRAMES),
            "--runs", str(runs), "--work", str(work),
            "--output", str(output), "--time-bound", str(time_bound)]
    if measure_after_frames is not None:
        argv.extend(["--measure-after-frames", str(measure_after_frames)])
    if build is not None:
        argv.extend(["--build-dir", str(build)])
    if profile is not None:
        argv.extend(["--profile", str(profile)])
    if build_binding is not None:
        argv.extend(["--build-binding", str(build_binding)])
    if profile_binding is not None:
        argv.extend(["--profile-binding", str(profile_binding)])
    return argv


class DeckHeadlessTest(unittest.TestCase):
    """The Phase 75 measured-window Deck headless path."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-headless75-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _inputs(self, **stub: Any) -> Dict[str, Any]:
        fixture = self.tmp / "fixture.bin"
        fixture.write_bytes(b"fixture bytes")
        fixture_sha = sha256_file(fixture)
        defaults: Dict[str, Any] = {
            "cycles": DECK_BUDGET,
            "budget_cycles": DECK_BUDGET,
            "frame_epoch": DECK_FRAMES - 1,
            "measured_cycles": DECK_MEASURED_CYCLES,
            "measured_wall_ns": DECK_MEASURED_WALL_NS,
            "warmup_frames": DECK_DISCARD,
        }
        defaults.update(stub)
        runner = write_headless_runner(self.tmp, fixture_sha, **defaults)
        build = write_build_dir(self.tmp / "build")
        profile = ROOT / "profiles" / "agb.json"
        work = self.tmp / "work"
        output = self.tmp / "deck-receipt.json"
        return {"fixture": fixture, "fixture_sha": fixture_sha,
                "runner": runner, "build": build, "profile": profile,
                "work": work, "output": output}

    def _run(self, inputs: Dict[str, Any], **kwargs: Any) -> Tuple[int, str, str]:
        return run_gate(deck_headless_argv(
            self.tmp, inputs["runner"], inputs["fixture"], inputs["work"],
            inputs["output"], build=inputs["build"],
            profile=inputs["profile"], **kwargs))

    def _write_packaged_bindings(self, inputs: Dict[str, Any]) -> Tuple[Path, Path]:
        build = gate.load_build_binding(inputs["build"])
        build_path = self.tmp / "build-binding.json"
        build_path.write_text(json.dumps(build))
        binding, fast_path = gate.load_expected_bindings("profiles/agb.json")
        packaged = dict(binding)
        packaged["fast_path"] = fast_path
        profile_path = self.tmp / "profile-binding.json"
        profile_path.write_text(json.dumps(packaged))
        return build_path, profile_path

    def test_deck_960_60_accepted(self) -> None:
        inputs = self._inputs()
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs)
        self.assertEqual(code, 0, err)
        receipt = json.loads(inputs["output"].read_text())
        self.assertEqual(receipt["schema"], gate.DECK_HEADLESS_SCHEMA)
        self.assertEqual(receipt["binding"]["fixture"]["frames"], DECK_FRAMES)
        self.assertEqual(receipt["runs"][0]["warmup_frames"], DECK_DISCARD)
        self.assertGreater(receipt["runs"][0]["measured_cycles"], 0)
        self.assertIn("core_ratio_deck", receipt["stats"])
        self.assertEqual(receipt["stats"]["median_core_ratio_deck"],
                         "0.900000")
        self.assertIn("median_core_ratio_deck", out)

    def test_zero_measured_wall_refused(self) -> None:
        inputs = self._inputs(measured_wall_ns=0)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs)
        self.assertEqual(code, 2)
        self.assertIn("headless-malformed", out)
        self.assertIn("headless-malformed", err)
        self.assertFalse(inputs["output"].exists())

    def test_missing_measured_wall_refused(self) -> None:
        inputs = self._inputs(measured_wall_ns=None)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs)
        self.assertEqual(code, 2)
        self.assertIn("headless-malformed", out)
        self.assertIn("headless-malformed", err)
        self.assertFalse(inputs["output"].exists())

    def test_wrong_warmup_refused(self) -> None:
        inputs = self._inputs(warmup_frames=DECK_DISCARD + 1)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = self._run(inputs)
        self.assertEqual(code, 2)
        self.assertIn("frame-window-mismatch", out)
        self.assertIn("frame-window-mismatch", err)
        self.assertFalse(inputs["output"].exists())

    def test_frames_without_discard_refused(self) -> None:
        inputs = self._inputs()
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, _err = self._run(inputs, measure_after_frames=0)
        self.assertEqual(code, 2)
        self.assertIn("frames-invalid", out)
        self.assertFalse(inputs["output"].exists())

    def test_packaged_binding_accepted(self) -> None:
        inputs = self._inputs()
        build_path, profile_path = self._write_packaged_bindings(inputs)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = run_gate(deck_headless_argv(
                self.tmp, inputs["runner"], inputs["fixture"], inputs["work"],
                inputs["output"], build_binding=build_path,
                profile_binding=profile_path))
        self.assertEqual(code, 0, err)
        receipt = json.loads(inputs["output"].read_text())
        self.assertEqual(receipt["binding"]["build"]["type"], "Release")
        self.assertEqual(receipt["binding"]["profile"]["profile"],
                         "profiles/agb.json")

    def test_packaged_binding_missing_refused(self) -> None:
        inputs = self._inputs()
        _build_path, profile_path = self._write_packaged_bindings(inputs)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = run_gate(deck_headless_argv(
                self.tmp, inputs["runner"], inputs["fixture"], inputs["work"],
                inputs["output"],
                build_binding=self.tmp / "absent-build-binding.json",
                profile_binding=profile_path))
        self.assertEqual(code, 2)
        self.assertIn("build-binding-missing", err)
        self.assertFalse(inputs["output"].exists())

    def test_profile_binding_missing_refused(self) -> None:
        inputs = self._inputs()
        build_path, _profile_path = self._write_packaged_bindings(inputs)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = run_gate(deck_headless_argv(
                self.tmp, inputs["runner"], inputs["fixture"], inputs["work"],
                inputs["output"], build_binding=build_path,
                profile_binding=self.tmp / "absent-profile-binding.json"))
        self.assertEqual(code, 2)
        self.assertIn("profile-binding-missing", err)
        self.assertFalse(inputs["output"].exists())

    def test_binding_conflict_refused(self) -> None:
        inputs = self._inputs()
        build_path, _profile_path = self._write_packaged_bindings(inputs)
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, out, err = run_gate(deck_headless_argv(
                self.tmp, inputs["runner"], inputs["fixture"], inputs["work"],
                inputs["output"], build=inputs["build"],
                build_binding=build_path))
        self.assertEqual(code, 2)
        self.assertIn("binding-conflict", err)
        self.assertFalse(inputs["output"].exists())

    def test_deck_statistics_median(self) -> None:
        runs = [
            {"measured_cycles": 67_108_864,
             "measured_wall_ns": DECK_MEASURED_WALL_NS},
            {"measured_cycles": 75_497_472,
             "measured_wall_ns": DECK_MEASURED_WALL_NS},
            {"measured_cycles": 83_886_080,
             "measured_wall_ns": DECK_MEASURED_WALL_NS},
        ]
        stats = gate.deck_statistics(runs)
        self.assertEqual(stats["median_core_ratio_deck"], "0.900000")
        self.assertEqual(stats["core_ratio_deck"]["min"], 0.8)
        self.assertEqual(stats["core_ratio_deck"]["max"], 1.0)

    def test_core_ratio_recompute_mismatch_refused(self) -> None:
        inputs = self._inputs()
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, _out, err = self._run(inputs)
        self.assertEqual(code, 0, err)
        receipt = json.loads(inputs["output"].read_text())
        receipt["runs"][0]["core_ratio_deck"] = "1.234567"
        path = self.tmp / "mutated.json"
        path.write_text(json.dumps(receipt))
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, _out, err = run_gate(
                ["validate-headroom", "--receipt", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("sample-mismatch", err)

    def test_repo_validates_kit_receipt(self) -> None:
        binding, fast_path = gate.load_expected_bindings(
            "profiles/agb-hle.json")
        inputs = self._inputs(
            bios_provider=binding["bios_provider"],
            profile_version=binding["contract_version"])
        inputs["profile"] = ROOT / "profiles" / "agb-hle.json"
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, _out, err = self._run(inputs)
        self.assertEqual(code, 0, err)
        # The kit records the packaged profile name, not the repository path.
        receipt = json.loads(inputs["output"].read_text())
        receipt["binding"]["profile"] = dict(binding, profile="agb-hle.json")
        self.assertEqual(receipt["binding"]["fast_path"], fast_path)
        path = self.tmp / "kit-receipt.json"
        path.write_text(json.dumps(receipt))
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, _out, err = run_gate(
                ["validate-headroom", "--receipt", str(path)])
        self.assertEqual(code, 0, err)

    def test_median_recompute_mismatch_refused(self) -> None:
        inputs = self._inputs()
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, _out, err = self._run(inputs)
        self.assertEqual(code, 0, err)
        receipt = json.loads(inputs["output"].read_text())
        receipt["stats"]["median_core_ratio_deck"] = "0.123456"
        path = self.tmp / "mutated.json"
        path.write_text(json.dumps(receipt))
        with Patched(PINNED_FIXTURE_SHA256=inputs["fixture_sha"]):
            code, _out, err = run_gate(
                ["validate-headroom", "--receipt", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("stat-mismatch", err)


def package_sums(package: Path) -> Dict[str, str]:
    sums: Dict[str, str] = {}
    for line in (package / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        sums[name] = digest
    return sums


def result_block(package: Path, frames: int = 1200,
                 wall_ns: int = 20_000_000_000,
                 audio_status: str = "available",
                 underrun: Optional[int] = 0,
                 occupancy: Optional[int] = 87,
                 measured_frames: int = 900,
                 measured_cycles: int = 900 * 280896,
                 measured_wall_ns: int = 15_000_000_000,
                 window_verdict: Optional[str] = None,
                 pacing: str = "uncapped",
                 result: str = "PASS",
                 run_nonce: str = "0123456789abcdef0123456789abcdef",
                 audio_driver: str = "pulse",
                 pacing_options_sha256: Optional[str] = None,
                 **overrides: Any) -> str:
    sums = package_sums(package)
    build_id = gate.manifest_values()["build_id"]
    if pacing_options_sha256 is None:
        pacing_options_sha256 = gate.pacing_options_digest(
            gate.performance_options(audio_driver))
    fps_milli, guest_fps, realtime_ratio = gate.derive_rates(frames, wall_ns)
    if window_verdict is None:
        window_verdict = gate.window_verdict(
            {"label": "measured", "cycles": measured_cycles,
             "wall_ns": measured_wall_ns})
    window_ratio = "%.6f" % float(
        gate.window_ratio(measured_cycles, measured_wall_ns))
    values: Dict[str, Any] = {
        "result": result,
        "kit_sha256": sums["deck-qualification.py"],
        "core_sha256": sums["gamebloke_libretro.so"],
        "core_version": build_id,
        "fixture_id": gate.PINNED_FIXTURE_ID,
        "fixture_sha256": sums["rkanoid-fast-smoke.gba"],
        "profile": gate.EXPECTED_PROFILE,
        "hle_services": ",".join(gate.EXPECTED_HLE_SERVICES),
        "schedule": gate.EXPECTED_SCHEDULE,
        "workload_id": gate.workload_identity(),
        "frames": frames,
        "wall_ns": wall_ns,
        "fps_milli": fps_milli,
        "guest_fps": guest_fps,
        "realtime_ratio": realtime_ratio,
        "input_timeline_sha256": gate.EXPECTED_INPUT_TIMELINE_SHA256,
        "qualification": "canonical-v1",
        "build_id": build_id,
        "rom_sha256": sums["rkanoid-fast-smoke.gba"],
        "hle_mask": gate.expected_hle_mask(),
        "guest_cycles": frames * gate.FRAME_CYCLES,
        "guest_instructions": 1000000,
        "semantic_digest": "c" * 64,
        "session_source": "core",
        "pacing": pacing,
        "audio_driver": audio_driver,
        "audio_sink": "batch",
        "audio_offered": 3000,
        "audio_accepted": 3000,
        "audio_shortfall": 0,
        "audio_dropped": 0,
        "audio_latency": 64,
        "measured_frames": measured_frames,
        "measured_cycles": measured_cycles,
        "measured_wall_ns": measured_wall_ns,
        "window_ratio": window_ratio,
        "window_verdict": window_verdict,
        "decision_rule": gate.DECISION_RULE,
        "audio_status": audio_status,
        "audio_underrun_likely": ("null" if underrun is None else underrun),
        "audio_occupancy_min": ("null" if occupancy is None else occupancy),
        "retroarch_version": "1.19.0",
        "deck_model": "Jupiter",
        "host_os_id": "steamos",
        "host_os_version": "3.5.0",
        "kernel_release": "6.11.0",
        "psi_cpu_some_avg10": "1.00",
        "load_norm_min": "0.100",
        "load_norm_median": "0.200",
        "load_norm_max": "0.300",
        "load_norm_spread": "0.200",
        "kit_cpu_wall": "0.050",
        "session_mode": "desktop",
        "power_source": "ac",
        "refresh_hz": "60.00",
        "flatpak_ref": "org.libretro.RetroArch/x86_64/stable",
        "flatpak_commit": "deadbeef",
        "scaling_governor": "schedutil",
        "scaling_cur_freq_mhz": "1600",
        "power_profile": "balanced",
        "time_bound_s": 600,
        "run_nonce": run_nonce,
        "pacing_options_sha256": pacing_options_sha256,
    }
    values.update(overrides)
    lines = [gate.SUMMARY_HEADER, "mode: deck"]
    for key in gate.DECK_SUMMARY_FIELDS:
        lines.append("%s: %s" % (key, values[key]))
    lines.append(gate.SUMMARY_FOOTER)
    return "\n".join(lines) + "\n"


def replace_field(block: str, key: str, value: Any) -> str:
    lines = block.splitlines()
    out: List[str] = []
    for line in lines:
        if line.startswith(key + ": "):
            if value is None:
                continue
            out.append("%s: %s" % (key, value))
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def swap_fields(block: str, first: str, second: str) -> str:
    lines = block.splitlines()
    ia = next(i for i, line in enumerate(lines)
              if line.startswith(first + ": "))
    ib = next(i for i, line in enumerate(lines)
              if line.startswith(second + ": "))
    lines[ia], lines[ib] = lines[ib], lines[ia]
    return "\n".join(lines) + "\n"


class DeckResultTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-result-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.package, self.core, self.fixture, self.fixture_sha,
         self.core_sha) = make_package(self.tmp)
        self.block_path = self.tmp / "block.txt"

    def _write_block(self, text: str) -> Path:
        self.block_path.write_text(text)
        return self.block_path

    def _validate(self, text: str) -> Tuple[int, str, str]:
        path = self._write_block(text)
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            return run_gate(["validate-result", "--block", str(path),
                             "--package", str(self.package)])

    def _assert_refused(self, text: str, reason: str) -> None:
        code, _out, err = self._validate(text)
        self.assertEqual(code, 2, err)
        self.assertEqual(err.count("refused"), 1, err)
        self.assertIn(reason, err)

    def test_complete_block_accepted(self) -> None:
        code, out, err = self._validate(result_block(self.package))
        self.assertEqual(code, 0, err)
        self.assertIn("result: valid", out)

    def test_non_loadable_core_accepted_by_manifest_binding(self) -> None:
        # The documented workflow validates a Deck-returned block on the Mac
        # with a package whose core is a Linux ELF the Mac cannot load. The
        # record boundary binds the block to the manifest source revision and
        # the packaged core bytes, never by dlopening the module.
        foreign = self.tmp / "foreign-package"
        shutil.copytree(self.package, foreign)
        core = foreign / "gamebloke_libretro.so"
        core.write_bytes(b"\x7fELF a foreign host cannot load this core")
        names = [line.split("  ", 1)[1]
                 for line in (foreign / "SHA256SUMS").read_text().splitlines()]
        entries = ["%s  %s" % (sha256_file(foreign / name), name)
                   for name in names]
        (foreign / "SHA256SUMS").write_text("\n".join(entries) + "\n")
        revision = gate.build_id_revision(gate.manifest_values()["build_id"])
        linux_style = "0.3.0+g%s.sffffffffffff" % revision
        block = replace_field(result_block(foreign), "core_version",
                              linux_style)
        block = replace_field(block, "build_id", linux_style)
        path = self._write_block(block)
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, out, err = run_gate(
                ["validate-result", "--block", str(path),
                 "--package", str(foreign)])
        self.assertEqual(code, 0, err)
        self.assertIn("result: valid", out)

    def test_posix_absolute_result_path_refused(self) -> None:
        # A home-directory token and a temporary-directory token both refuse.
        home = "/" + "Users/owner/rom.gba"
        for token in (home, "/tmp/evidence.json"):
            with self.subTest(token=token):
                block = result_block(self.package, deck_model=token)
                self._assert_refused(block, "result-path")

    def test_windows_drive_result_path_refused(self) -> None:
        token = "C:" + "\\Users\\owner\\rom.gba"
        block = result_block(self.package, deck_model=token)
        self._assert_refused(block, "result-path")

    def test_system_prefix_result_path_passes(self) -> None:
        block = result_block(self.package, deck_model="/proc/pressure/cpu")
        code, out, err = self._validate(block)
        self.assertEqual(code, 0, err)
        self.assertIn("result: valid", out)

    def test_non_pinned_rom_digest_refused(self) -> None:
        block = result_block(self.package, rom_sha256="deadbeef" * 8)
        self._assert_refused(block, "rom-digest-mismatch")

    def test_refusal_detail_redacts_paths_and_log_tails(self) -> None:
        home = "/" + "Users/owner/retroarch.log"
        detail = "; log %s: [INFO] 12:34:56 loaded core" % home
        exc = gate.KitError("retroarch-exited-early", detail)
        err = io.StringIO()
        with redirect_stderr(err):
            gate.print_refusal(exc)
        output = err.getvalue()
        self.assertIn("retroarch-exited-early", output)
        self.assertNotIn(home, output)
        self.assertNotIn("12:34:56", output)

    def test_refusal_detail_redacts_assignment_path(self) -> None:
        # A path written after ``=`` must be reduced to its basename too.
        path = "/" + "Users/owner/retroarch.log"
        redacted = gate.redact_refusal_detail(
            "log_path=%s is unreadable" % path)
        self.assertNotIn(path, redacted)
        self.assertNotIn("Users/owner", redacted)
        self.assertIn("retroarch.log", redacted)

    def test_assignment_form_result_path_refused(self) -> None:
        windows = "C:" + "\\Users\\owner\\rom.gba"
        for token in ("--rom=private/owner-roms/x.gba",
                      "log_path=" + "~" + "/x",
                      "--core=" + windows):
            with self.subTest(token=token):
                block = result_block(self.package, deck_model=token)
                self._assert_refused(block, "result-path")

    def test_separator_form_result_path_refused(self) -> None:
        # The colon, arrow, pipe, and angle forms must classify the value after
        # the separator, not only the token start.
        for token in ("--rom:private/owner-roms/x.gba",
                      "note:private/x",
                      "note:../x",
                      "--rom=>/" + "Users/owner/x.gba",
                      "output ->/" + "Users/owner/x.gba",
                      "|/" + "Users/owner/x.gba|",
                      "</" + "Users/owner/x.gba>"):
            with self.subTest(token=token):
                block = result_block(self.package, deck_model=token)
                self._assert_refused(block, "result-path")

    def test_url_result_path_passes(self) -> None:
        # A URL or scp-style git reference is not a private path.
        for token in ("https://github.com/szTheory/gamebloke/pull/123",
                      "http://localhost:8080/",
                      "git@github.com:szTheory/gamebloke.git"):
            with self.subTest(token=token):
                block = result_block(self.package, deck_model=token)
                code, out, err = self._validate(block)
                self.assertEqual(code, 0, err)
                self.assertIn("result: valid", out)

    def test_file_uri_result_path_refused(self) -> None:
        # A local file URI carries a host path and still refuses.
        block = result_block(self.package,
                             deck_model="file:///" + "Users/owner/x.gba")
        self._assert_refused(block, "result-path")

    def test_refusal_detail_preserves_urls(self) -> None:
        url = "https://github.com/szTheory/gamebloke/pull/123"
        redacted = gate.redact_refusal_detail("see %s for details" % url)
        self.assertIn(url, redacted)

    def test_scheme_with_local_path_is_not_a_reference(self) -> None:
        # Only a reference scheme with a real authority is exempt.
        for token in ("vscode://file/" + "Users/owner/x.py",
                      "C://" + "Users/owner/x.gba",
                      "https:///" + "Users/owner/x.gba"):
            with self.subTest(token=token):
                self.assertTrue(gate._classify_result_token(token), token)
        redacted = gate.redact_refusal_detail(
            "see vscode://file/" + "Users/owner/x.py for details")
        self.assertNotIn("Users/owner", redacted)

    def test_refusal_detail_redacts_separator_path(self) -> None:
        path = "/" + "Users/owner/retroarch.log"
        for detail in ("note:private/x is unreadable",
                       "output ->%s" % path,
                       "|%s|" % path):
            with self.subTest(detail=detail):
                redacted = gate.redact_refusal_detail(detail)
                self.assertNotIn(path, redacted)
                self.assertNotIn("private/x", redacted)

    def test_missing_field_refused(self) -> None:
        block = replace_field(result_block(self.package), "guest_fps", None)
        self._assert_refused(block, "result-field-missing")

    def test_extra_field_refused(self) -> None:
        block = result_block(self.package).replace(
            gate.SUMMARY_FOOTER, "extra: value\n" + gate.SUMMARY_FOOTER)
        self._assert_refused(block, "result-field-unknown")

    def test_out_of_order_field_refused(self) -> None:
        block = swap_fields(result_block(self.package), "frames", "wall_ns")
        self._assert_refused(block, "result-field-order")

    def test_malformed_number_refused(self) -> None:
        block = replace_field(result_block(self.package), "frames", "abc")
        self._assert_refused(block, "result-malformed")

    def test_missing_value_refused(self) -> None:
        block = replace_field(result_block(self.package), "retroarch_version",
                              "")
        self._assert_refused(block, "result-source-missing")

    def test_malformed_digest_refused(self) -> None:
        block = replace_field(result_block(self.package), "kit_sha256", "xyz")
        self._assert_refused(block, "result-malformed")

    def test_digest_absent_from_manifest_refused(self) -> None:
        block = replace_field(result_block(self.package), "kit_sha256",
                              "a" * 64)
        self._assert_refused(block, "result-digest-mismatch")

    def test_extra_package_file_refused(self) -> None:
        (self.package / "extra.txt").write_text("x")
        self._assert_refused(result_block(self.package), "package-allowlist")

    def test_missing_manifest_entry_refused(self) -> None:
        block = result_block(self.package)
        sums = self.package / "SHA256SUMS"
        lines = [line for line in sums.read_text().splitlines()
                 if not line.endswith("  gamebloke_libretro.so")]
        sums.write_text("\n".join(lines) + "\n")
        self._assert_refused(block, "package-allowlist")

    def test_available_null_underrun_refused(self) -> None:
        block = result_block(self.package, audio_status="available",
                             underrun=None, occupancy=None)
        self._assert_refused(block, "audio-status-inconsistent")

    def test_inactive_numeric_underrun_refused(self) -> None:
        block = result_block(self.package, audio_status="inactive",
                             underrun=0, occupancy=87)
        self._assert_refused(block, "audio-status-inconsistent")

    def test_unavailable_numeric_occupancy_refused(self) -> None:
        block = result_block(self.package, audio_status="unavailable",
                             underrun=None, occupancy=87)
        self._assert_refused(block, "audio-status-inconsistent")

    def test_inactive_audio_is_observed(self) -> None:
        code, out, err = self._validate(result_block(
            self.package, audio_status="inactive", underrun=None,
            occupancy=None))
        self.assertEqual(code, 0, err)
        self.assertIn("audio_status=inactive", out)
        self.assertIn("window_verdict=native", out)

    def test_unavailable_audio_is_observed(self) -> None:
        code, out, err = self._validate(result_block(
            self.package, audio_status="unavailable", underrun=None,
            occupancy=None))
        self.assertEqual(code, 0, err)
        self.assertIn("audio_status=unavailable", out)
        self.assertIn("window_verdict=native", out)

    def test_comparability_block_is_labelled(self) -> None:
        code, out, err = self._validate(result_block(
            self.package, frames=600, wall_ns=10_000_000_000,
            measured_frames=600, measured_cycles=600 * 280896,
            measured_wall_ns=10_000_000_000,
            window_verdict="comparability"))
        self.assertEqual(code, 0, err)
        self.assertIn("window_verdict=comparability", out)

    def test_changed_workload_id_refused(self) -> None:
        block = replace_field(result_block(self.package), "workload_id",
                              "0" * 64)
        self._assert_refused(block, "workload-id-mismatch")

    def test_non_uncapped_pacing_refused(self) -> None:
        block = result_block(self.package, pacing="vsync-paced")
        self._assert_refused(block, "unmeasured-pacing")

    def test_changed_pacing_digest_refused(self) -> None:
        block = replace_field(result_block(self.package),
                              "pacing_options_sha256", "0" * 64)
        self._assert_refused(block, "pacing-options-mismatch")

    def test_non_core_session_source_refused(self) -> None:
        block = replace_field(result_block(self.package), "session_source",
                              "windows")
        self._assert_refused(block, "result-session-source")

    def test_malformed_nonce_refused(self) -> None:
        block = replace_field(result_block(self.package), "run_nonce", "xyz")
        self._assert_refused(block, "result-malformed")

    def test_fps_milli_mismatch_refused(self) -> None:
        block = replace_field(result_block(self.package), "fps_milli",
                              "60001")
        self._assert_refused(block, "result-rate-mismatch")

    def test_guest_fps_mismatch_refused(self) -> None:
        block = replace_field(result_block(self.package), "guest_fps",
                              "60.001")
        self._assert_refused(block, "result-rate-mismatch")

    def test_realtime_ratio_mismatch_refused(self) -> None:
        block = replace_field(result_block(self.package), "realtime_ratio",
                              "1.004")
        self._assert_refused(block, "result-rate-mismatch")

    def test_guest_instructions_above_cycles_refused(self) -> None:
        # The validator must re-apply the generator's bound: the machine cannot
        # retire more instructions than cycles.
        block = replace_field(result_block(self.package), "guest_instructions",
                              "999999999999999")
        self._assert_refused(block, "guest-work-inconsistent")

    def test_guest_cycles_outside_frame_bound_refused(self) -> None:
        # Above the frame-derived upper bound and at or above measured_cycles,
        # so only the new bound catches it (the pre-fix validator accepts it).
        block = replace_field(result_block(self.package), "guest_cycles",
                              str(1200 * gate.FRAME_CYCLES + 1))
        self._assert_refused(block, "guest-work-inconsistent")

    def test_measured_cycles_outside_frame_bound_refused(self) -> None:
        block = replace_field(result_block(self.package), "measured_cycles",
                              "1")
        self._assert_refused(block, "result-rate-mismatch")

    def test_recorded_window_verdict_disagreement_refused(self) -> None:
        block = replace_field(result_block(self.package), "window_verdict",
                              "shortfall")
        self._assert_refused(block, "result-verdict-mismatch")

    def test_core_version_mismatch_refused(self) -> None:
        block = replace_field(result_block(self.package), "core_version",
                              "0.2.9")
        self._assert_refused(block, "core-version-mismatch")

    def test_core_version_without_source_revision_refused(self) -> None:
        # The block's core_version and build_id agree with each other and carry
        # the expected prefix, but neither embeds a source revision, so the
        # block cannot be bound to the tracked manifest.
        block = replace_field(result_block(self.package), "core_version",
                              "0.3.0+test")
        block = replace_field(block, "build_id", "0.3.0+test")
        self._assert_refused(block, "build-id-mismatch")

    def test_linux_style_build_id_suffix_accepted(self) -> None:
        # A Deck core built by the Linux lane reports the same source revision
        # with a different compiler-specific fingerprint suffix. The record
        # boundary accepts it and records the running core's build id.
        manifest_id = gate.manifest_values()["build_id"]
        revision = gate.build_id_revision(manifest_id)
        linux_style = "0.3.0+g%s.sffffffffffff" % revision
        block = replace_field(result_block(self.package), "core_version",
                              linux_style)
        block = replace_field(block, "build_id", linux_style)
        code, out, err = self._validate(block)
        self.assertEqual(code, 0, err)
        self.assertIn("result: valid", out)

    def test_build_id_different_source_revision_refused(self) -> None:
        block = replace_field(result_block(self.package), "core_version",
                              "0.3.0+g000000000000.s0123456789ab")
        block = replace_field(block, "build_id",
                              "0.3.0+g000000000000.s0123456789ab")
        self._assert_refused(block, "build-id-mismatch")

    def test_fixture_id_mismatch_refused(self) -> None:
        block = replace_field(result_block(self.package), "fixture_id",
                              "other")
        self._assert_refused(block, "fixture-binding-invalid")

    def test_profile_mismatch_refused(self) -> None:
        block = replace_field(result_block(self.package), "profile", "agb")
        self._assert_refused(block, "profile-binding-mismatch")

    def test_schedule_mismatch_refused(self) -> None:
        block = replace_field(result_block(self.package), "schedule",
                              "start=5:3")
        self._assert_refused(block, "schedule-mismatch")

    def test_frames_below_minimum_refused(self) -> None:
        block = replace_field(result_block(self.package), "frames", "599")
        self._assert_refused(block, "result-malformed")

    def test_time_bound_below_minimum_refused(self) -> None:
        block = replace_field(result_block(self.package), "time_bound_s",
                              "599")
        self._assert_refused(block, "result-malformed")

    def test_claim_key_refused(self) -> None:
        block = result_block(self.package).replace(
            gate.SUMMARY_FOOTER, "speed_verdict: fast\n" + gate.SUMMARY_FOOTER)
        self._assert_refused(block, "result-claim-violated")

    def test_private_path_refused(self) -> None:
        # Split so the tracked tree carries no literal home path while the
        # validator still sees one.
        block = replace_field(result_block(self.package), "deck_model",
                              "/home" + "/deck")
        self._assert_refused(block, "result-path")

    def test_private_block_path_refused(self) -> None:
        private = self.tmp / "private"
        private.mkdir()
        path = private / "block.txt"
        path.write_text(result_block(self.package))
        code, _out, err = run_gate(
            ["validate-result", "--block", str(path), "--package",
             str(self.package)])
        self.assertEqual(code, 2)
        self.assertIn("private-path", err)

    def test_private_package_path_refused(self) -> None:
        private = self.tmp / "private"
        private.mkdir()
        path = self._write_block(result_block(self.package))
        code, _out, err = run_gate(
            ["validate-result", "--block", str(path), "--package",
             str(private)])
        self.assertEqual(code, 2)
        self.assertIn("private-path", err)

    def test_refused_result_block_refused(self) -> None:
        block = result_block(self.package, result="REFUSED")
        self._assert_refused(block, "result-not-pass")

    def test_missing_header_refused(self) -> None:
        block = result_block(self.package).replace(
            gate.SUMMARY_HEADER + "\n", "")
        self._assert_refused(block, "result-delimiter-mismatch")

    def test_wrong_mode_refused(self) -> None:
        block = result_block(self.package).replace(
            "mode: deck", "mode: headless")
        self._assert_refused(block, "result-mode-mismatch")

    def _record(self, existing: Optional[str] = None) -> Path:
        record = self.tmp / "record.md"
        content = "## Deck result (verbatim)\n\n```text\n"
        if existing is not None:
            content += existing
        content += "```\n\n## What it does not show\n\n- commercial titles\n"
        record.write_text(content)
        return record

    def _record_run(self, block_text: str,
                    record: Path,
                    package: Optional[Path] = None) -> Tuple[int, str, str]:
        path = self._write_block(block_text)
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            return run_gate(["record-result", "--block", str(path),
                             "--record", str(record),
                             "--package", str(package or self.package)])

    def _recorded_block(self, record: Path) -> str:
        lines = record.read_text().splitlines()
        start = lines.index("```text") + 1
        end = lines.index("```", start)
        return "\n".join(lines[start:end]) + "\n"

    def test_record_result_is_byte_verbatim(self) -> None:
        block_text = result_block(self.package)
        record = self._record()
        code, _out, err = self._record_run(block_text, record)
        self.assertEqual(code, 0, err)
        self.assertEqual(self._recorded_block(record), block_text)
        self.assertIn("### Parsed result", record.read_text())

    def test_record_result_second_read_equals_block(self) -> None:
        block_text = result_block(self.package)
        record = self._record()
        self._record_run(block_text, record)
        self.assertEqual(self._recorded_block(record), block_text)

    def test_record_result_refuses_different_existing_block(self) -> None:
        first = result_block(self.package)
        second = result_block(self.package, wall_ns=11_000_000_000)
        record = self._record(existing=first)
        code, _out, err = self._record_run(second, record)
        self.assertEqual(code, 2)
        self.assertIn("record-conflict", err)

    def test_record_result_refuses_private_path(self) -> None:
        block = replace_field(result_block(self.package), "deck_model",
                              "/home" + "/deck")
        record = self._record()
        before = record.read_text()
        code, _out, err = self._record_run(block, record)
        self.assertEqual(code, 2)
        self.assertIn("result-path", err)
        self.assertEqual(record.read_text(), before)

    def test_record_result_refuses_digest_absent_from_package(self) -> None:
        block = replace_field(result_block(self.package), "kit_sha256",
                              "a" * 64)
        record = self._record()
        before = record.read_text()
        code, _out, err = self._record_run(block, record)
        self.assertEqual(code, 2)
        self.assertIn("result-digest-mismatch", err)
        self.assertEqual(record.read_text(), before)

    def test_record_result_refuses_self_asserted_build_id(self) -> None:
        # A block from a different build, with core_sha256 corrected to a
        # package whose core reports that build: the self-asserted build_id is
        # still not the tracked manifest build_id, so it is refused.
        other_tmp = self.tmp / "other-package"
        other_tmp.mkdir()
        other_package, _core, _fixture, _fixture_sha, _core_sha = \
            make_package(other_tmp, core_version="0.3.0+test")
        block = result_block(other_package, core_version="0.3.0+test",
                             build_id="0.3.0+test")
        record = self._record()
        before = record.read_text()
        code, _out, err = self._record_run(block, record,
                                           package=other_package)
        self.assertEqual(code, 2)
        self.assertIn("build-id-mismatch", err)
        self.assertEqual(record.read_text(), before)

    def test_record_result_refuses_claim_key(self) -> None:
        block = result_block(self.package).replace(
            gate.SUMMARY_FOOTER, "speed_verdict: fast\n" + gate.SUMMARY_FOOTER)
        record = self._record()
        before = record.read_text()
        code, _out, err = self._record_run(block, record)
        self.assertEqual(code, 2)
        self.assertIn("result-claim-violated", err)
        self.assertEqual(record.read_text(), before)

    def test_record_result_refuses_missing_section(self) -> None:
        record = self.tmp / "no-section.md"
        record.write_text("# Record\n\nNo result section.\n")
        code, _out, err = self._record_run(result_block(self.package), record)
        self.assertEqual(code, 2)
        self.assertIn("record-section-missing", err)

    def test_record_result_refuses_unclosed_parsed_fence(self) -> None:
        record = self.tmp / "unclosed-parsed.md"
        record.write_text(
            "## Deck result (verbatim)\n\n```text\n```\n\n"
            "### Parsed result\n\n```json\n{\"status\": \"accepted\"}\n"
            "## What it does not show\n\n- commercial titles\n")
        before = record.read_text()
        code, _out, err = self._record_run(result_block(self.package), record)
        self.assertEqual(code, 2)
        self.assertIn("record-parsed-unclosed", err)
        self.assertEqual(record.read_text(), before)
        self.assertIn("## What it does not show", record.read_text())

    def test_record_result_refuses_unclosed_parsed_fence_before_later_fence(
            self) -> None:
        # The json block is unclosed, but a later section has its own closing
        # fence. A forward scan would bind to that later fence and delete the
        # section between; the heading guard must refuse instead.
        record = self.tmp / "unclosed-parsed-later.md"
        record.write_text(
            "## Deck result (verbatim)\n\n```text\n```\n\n"
            "### Parsed result\n\n```json\n{\"status\": \"accepted\"}\n"
            "## What it does not show\n\n- commercial titles\n\n"
            "```sh\necho hi\n```\n")
        before = record.read_text()
        code, _out, err = self._record_run(result_block(self.package), record)
        self.assertEqual(code, 2)
        self.assertIn("record-parsed-unclosed", err)
        self.assertEqual(record.read_text(), before)
        self.assertIn("## What it does not show", record.read_text())
        self.assertIn("echo hi", record.read_text())

    def test_record_result_refuses_parsed_heading_without_fence(self) -> None:
        # The heading has no fence of its own, but a later section does. A
        # forward fence scan would bind to the later fence and delete every
        # tracked line between the heading and that section.
        record = self.tmp / "parsed-no-fence.md"
        record.write_text(
            "## Deck result (verbatim)\n\n```text\n```\n\n"
            "### Parsed result\n\n"
            "## What it does not show\n\n```sh\necho hi\n```\n")
        before = record.read_text()
        code, _out, err = self._record_run(result_block(self.package), record)
        self.assertEqual(code, 2)
        self.assertIn("record-parsed-malformed", err)
        self.assertEqual(record.read_text(), before)
        self.assertIn("## What it does not show", record.read_text())
        self.assertIn("echo hi", record.read_text())


class CoreVersionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-core-version-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_version_read_from_the_exact_module(self) -> None:
        core = build_stub_core(self.tmp / "gamebloke_libretro.so")
        self.assertEqual(gate.core_library_version(core),
                         gate.manifest_values()["build_id"])

    def test_version_mismatch_refused(self) -> None:
        core = build_stub_core(self.tmp / "gamebloke_libretro.so", "9.9.9")
        with self.assertRaises(gate.KitError) as caught:
            gate.core_library_version(core)
        self.assertEqual(caught.exception.code, "core-version-mismatch")

    def test_unreadable_module_refused(self) -> None:
        core = self.tmp / "not-a-library.so"
        core.write_bytes(b"not a shared object")
        with self.assertRaises(gate.KitError) as caught:
            gate.core_library_version(core)
        self.assertEqual(caught.exception.code, "core-version-unreadable")


class ConfigIsolationTest(unittest.TestCase):
    def test_core_options_and_config_writes_stay_in_work(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            work.mkdir()
            config = gate.write_retroarch_config(work)
            text = config.read_text()
            self.assertTrue((work / "config").is_dir())
            self.assertTrue((work / "playlists").is_dir())
        self.assertIn('config_save_on_exit = "false"', text)
        self.assertIn('core_options_path = "%s"' % (work / "core-options.cfg"),
                      text)
        self.assertIn('rgui_config_directory = "%s"' % (work / "config"), text)
        self.assertIn('playlist_directory = "%s"' % (work / "playlists"), text)
        self.assertIn('content_history_path = "%s"' %
                      (work / "playlists" / "content_history.lpl"), text)
        values = {line.split(" = ", 1)[0]: line.split(" = ", 1)[1].strip('"')
                  for line in text.splitlines() if " = " in line}
        self.assertIn("network_cmd_port", values)
        self.assertIn("network_remote_base_port", values)
        self.assertNotEqual(values["network_cmd_port"],
                            values["network_remote_base_port"])

    def test_driver_name_injection_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            work.mkdir()
            with self.assertRaises(gate.KitError) as caught:
                gate.write_retroarch_config(
                    work, video_driver='null"\ngamebloke_hle = "agb')
            self.assertEqual(caught.exception.code, "driver-invalid")
            self.assertFalse((work / "retroarch.cfg").exists())

    def test_work_path_injection_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / 'work"bad'
            work.mkdir()
            with self.assertRaises(gate.KitError) as caught:
                gate.write_retroarch_config(work)
            self.assertEqual(caught.exception.code, "config-invalid")
            self.assertFalse((work / "retroarch.cfg").exists())


class CombineFixtureBindingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-combine-binding-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.package, self.core, self.fixture, self.fixture_sha,
         self.core_sha) = make_package(self.tmp)

    def test_foreign_fixture_digest_refused(self) -> None:
        foreign = "1" * 64
        paths = []
        for index in range(3):
            block = result_block(self.package, run_nonce=run_nonce(index))
            # The workload id stays canonical; the recorded fixture digest is
            # the foreign value the kit must refuse.
            block = replace_field(block, "fixture_sha256", foreign)
            path = self.tmp / ("run%d.txt" % index)
            path.write_text(block)
            paths.append(path)
        with Patched(PINNED_FIXTURE_SHA256=self.fixture_sha):
            code, _out, err = run_gate(
                ["combine", "--run", str(paths[0]), "--run", str(paths[1]),
                 "--run", str(paths[2])])
        self.assertEqual(code, 2)
        self.assertIn("fixture-binding-invalid", err)


if __name__ == "__main__":
    unittest.main()
