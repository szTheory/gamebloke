#!/usr/bin/env python3
"""Phase 72 self-validating Deck qualification kit.

One executable path with five subcommands:

* ``self-check`` validates the Mac-side inputs (runner, fixture digest, profile,
  build flags, and the pinned Phase 70 video/PCM outputs) before printing one
  summary block. It never launches RetroArch.
* ``build-core`` builds the Linux x86-64 libretro module through the pinned
  ``scripts/linux-lane.sh`` ``retain-module`` mode and records the ``file``
  architecture.
* ``package`` copies exactly the kit script, the core, the ``.gba`` fixture, the
  two renamed notices, and a ``SHA256SUMS`` manifest.
* ``deck`` runs from the package directory alone, refuses a run it cannot
  verify, launches RetroArch on loopback, sends Start/A/Right over Remote
  RetroPad, and prints one summary block.
* ``rehearse`` parses a canned telemetry log with the same session parser and
  renderer, without launching RetroArch.

The module imports only the Python standard library at module scope. The
repository gates in ``tests/gates`` are imported lazily inside ``self-check``
only, so the ``deck`` path runs from the package directory alone. The embedded
constants are the Deck binding: they are asserted against the tracked profile by
``tests/gates/test_deck_qualification.py``, never read from the repository by
the deck path.

The kit is diagnostic and qualification evidence. It makes no compatibility,
accuracy, or presentation claim beyond the one measured Deck session.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

# --- Embedded Deck constants ------------------------------------------------
#
# The tracked profile profiles/agb-hle.json is the authority. A repository-side
# unit test reads that file and asserts every constant below still matches it.
PINNED_FIXTURE_ID = "rkanoid-fast-smoke"
PINNED_FIXTURE_SHA256 = (
    "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48")
EXPECTED_PROFILE = "agb-hle"
EXPECTED_PROFILE_ID = "agb"
EXPECTED_PROFILE_VERSION = 8
EXPECTED_BIOS_PROVIDER = (
    "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq,div,sqrt,"
    "lz77uncompvram,registerramreset,haltcnt,rluncompvram,rluncompwram,"
    "lz77uncompwram,huffuncomp")
EXPECTED_HLE_SERVICES = (
    "cpuset",
    "cpufastset",
    "halt",
    "intrwait",
    "vblankintrwait",
    "irq",
    "div",
    "sqrt",
    "lz77uncompvram",
    "registerramreset",
    "haltcnt",
    "rluncompvram",
    "rluncompwram",
    "lz77uncompwram",
    "huffuncomp",
)
EXPECTED_SCHEDULE = "start=5:3,a=8:2,right=10:2"
EXPECTED_CORE_VERSION = "0.3.0"

# The Phase 70 pinned 20-frame expected outputs. Their source is
# tests/gates/homebrew_rkanoid.cmake; test_deck_qualification.py reads that file
# and asserts these two values still match.
EXPECTED_FRAMES = 20
EXPECTED_AUDIO_CYCLES = 5616640
EXPECTED_VIDEO_SHA256 = (
    "d019495a08497d0bd61e6b510b09a9b7558bb4e80641e8bcc740717df8cf78ac")
EXPECTED_PCM_SHA256 = (
    "9bb2b6bbcd4f1973592a2dc602fa9da25af47645f2f8370df8ed160cb3ec8852")

# The one summary field order shared by deck, rehearse, and Plan 03's
# validate-result.
DECK_SUMMARY_FIELDS = (
    "result",
    "kit_sha256",
    "core_sha256",
    "core_version",
    "fixture_id",
    "fixture_sha256",
    "profile",
    "hle_services",
    "schedule",
    "frames",
    "wall_ns",
    "fps_milli",
    "guest_fps",
    "realtime_ratio",
    "audio_status",
    "audio_underrun_likely",
    "audio_occupancy_min",
    "finish_line",
    "finish_line_met",
    "retroarch_version",
    "deck_model",
    "steamos_version",
    "time_bound_s",
)

FINISH_LINE = "59.73-fps-no-underrun"
FINISH_LINE_FPS = 59.73
FRAME_CYCLES = 280896
REALTIME_CYCLES_PER_SECOND = 16777216

SUMMARY_HEADER = "===== DECK QUALIFICATION SUMMARY ====="
SUMMARY_FOOTER = "====================================="

DECK_MIN_FRAMES = 600
DECK_DEFAULT_FRAMES = 600
DECK_DEFAULT_TIME_BOUND = 600
SELF_CHECK_DEFAULT_TIME_BOUND = 180

# Remote RetroPad is the libretro joypad protocol, not the GBA key mask.
RETRO_DEVICE_JOYPAD = 1
RETRO_DEVICE_ID_JOYPAD_B = 0
REMOTE_RETROPAD_PORT = 55400
COMMAND_INTERFACE_PORT = 55355
RETRO_PAD_ORDER = (
    ("start", 3),
    ("a", 8),
    ("right", 7),
)

PROCESS_TIMEOUT = 300.0
RESULT_LIMIT = 4 * 1024 * 1024
LOG_LIMIT = 16 * 1024 * 1024
MAX_INTEGER = 10 ** 15
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SHA256SUMS_RE = re.compile(r"^([0-9a-f]{64})  (.+)$")
TELEMETRY_PREFIX = "Gamebloke telemetry"
TELEMETRY_ORDER = (
    "schema",
    "kind",
    "window_frames",
    "session_frames",
    "window_wall_ns",
    "session_wall_ns",
    "run_mean_ns",
    "fps_milli",
    "audio_sink",
    "audio_offered",
    "audio_accepted",
    "audio_shortfall",
    "audio_dropped",
    "audio_status",
    "audio_underrun_likely",
    "audio_occupancy_min",
)
SESSION_KEYS = (
    "schema",
    "kind",
    "session_frames",
    "session_wall_ns",
    "run_mean_ns",
    "fps_milli",
    "audio_sink",
    "audio_offered",
    "audio_accepted",
    "audio_shortfall",
    "audio_dropped",
    "audio_status",
    "audio_underrun_likely",
    "audio_occupancy_min",
)
WINDOW_KEYS = (
    "schema",
    "kind",
    "window_frames",
    "window_wall_ns",
    "run_mean_ns",
    "fps_milli",
    "audio_sink",
    "audio_offered",
    "audio_accepted",
    "audio_shortfall",
    "audio_dropped",
    "audio_status",
    "audio_underrun_likely",
    "audio_occupancy_min",
)
AUDIO_STATUSES = ("available", "inactive", "unavailable")

# The repository root and the kit's own path. Computed at import without
# reading any file; the deck path never uses ROOT.
ROOT = Path(__file__).resolve().parents[1]
KIT_PATH = Path(__file__).resolve()

# A bounded amount of state shared with the signal handler.
_SUMMARY_EMITTED = False
_ACTIVE_PROCESS: Optional[subprocess.Popen] = None


class KitError(Exception):
    """A stable lowercase-hyphenated refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise KitError(code, detail)


# --- Generic helpers --------------------------------------------------------


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_bytes(path: Path, data: bytes) -> None:
    temp = path.with_name(path.name + ".tmp-%d" % os.getpid())
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
        raise


def atomic_write_json(path: Path, value: Dict[str, Any]) -> None:
    payload = (json.dumps(value, indent=2, sort_keys=True,
                          allow_nan=False) + "\n").encode("utf-8")
    atomic_write_bytes(path, payload)


def lstat_regular(path: Path, label: str) -> os.stat_result:
    try:
        info = path.lstat()
    except OSError as exc:
        refuse(label + "-missing", "%s: %s" % (label, exc.__class__.__name__))
    if stat.S_ISLNK(info.st_mode):
        refuse(label + "-symlink", "%s must not be a symlink" % label)
    if not stat.S_ISREG(info.st_mode):
        refuse(label + "-not-regular", "%s must be a regular file" % label)
    return info


def lstat_directory(path: Path, label: str) -> os.stat_result:
    try:
        info = path.lstat()
    except OSError as exc:
        refuse(label + "-missing", "%s: %s" % (label, exc.__class__.__name__))
    if stat.S_ISLNK(info.st_mode):
        refuse(label + "-symlink", "%s must not be a symlink" % label)
    if not stat.S_ISDIR(info.st_mode):
        refuse(label + "-not-directory", "%s must be a directory" % label)
    return info


def check_private(path: Path, label: str) -> None:
    for part in Path(path).parts:
        if part == "private":
            refuse("private-path", "%s contains a private path component" % label)


def ensure_work_dir(work: Path) -> None:
    check_private(work, "work")
    if work.exists():
        lstat_directory(work, "work")
    else:
        try:
            work.mkdir(parents=True)
        except OSError as exc:
            refuse("work-unwritable", "work: %s" % exc.__class__.__name__)


def is_loopback_available() -> bool:
    # Linux names the loopback interface "lo"; macOS names it "lo0". Both are
    # the loopback the command interface and Remote RetroPad use.
    try:
        names = [name for _, name in socket.if_nameindex()]
    except OSError:
        return False
    return any(name == "lo" or name.startswith("lo") for name in names)


def is_hex64(text: Any) -> bool:
    return isinstance(text, str) and SHA256_RE.match(text) is not None


def read_text_bounded(path: Path, limit: int, label: str) -> str:
    lstat_regular(path, label)
    if path.stat().st_size > limit:
        refuse(label + "-too-large", "%s exceeds %d bytes" % (label, limit))
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def read_sha256sums(path: Path) -> Dict[str, str]:
    if not path.exists():
        refuse("kit-manifest-missing", "SHA256SUMS is missing")
    lstat_regular(path, "sha256sums")
    text = read_text_bounded(path, 1024 * 1024, "sha256sums")
    entries: Dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = SHA256SUMS_RE.match(line)
        if match is None:
            refuse("kit-manifest-malformed",
                   "SHA256SUMS line is not '<hex>  <name>'")
        digest, name = match.group(1), match.group(2)
        if name in entries:
            refuse("kit-manifest-malformed", "SHA256SUMS names %s twice" % name)
        entries[name] = digest
    return entries


def emit_summary(mode: str, fields: Dict[str, Any]) -> None:
    """Print exactly one summary block for this process."""
    global _SUMMARY_EMITTED
    if _SUMMARY_EMITTED:
        return
    _SUMMARY_EMITTED = True
    print(SUMMARY_HEADER)
    print("mode: %s" % mode)
    order = DECK_SUMMARY_FIELDS if mode == "deck" else SELF_CHECK_FIELDS
    for key in order:
        value = fields.get(key, "")
        if key == "result":
            value = str(value).upper()
        if isinstance(value, bool):
            value = "true" if value else "false"
        print("%s: %s" % (key, value))
        if key == "result" and fields.get("reason"):
            print("reason: %s" % fields["reason"])
    print(SUMMARY_FOOTER)


SELF_CHECK_FIELDS = (
    "result",
    "runner_sha256",
    "fixture_sha256",
    "profile_sha256",
    "profile_id",
    "profile_version",
    "bios_provider",
    "build_type",
    "compiler_id",
    "compiler_version",
    "expected_output_matched",
    "time_bound_s",
)


def progress(step: int, total: int, name: str) -> None:
    print("progress: %d/%d %s" % (step, total, name), flush=True)


def print_refusal(exc: KitError) -> None:
    print("deck-qualification: refused %s: %s" % (exc.code, exc.detail),
          file=sys.stderr, flush=True)


def convert_gate_error(exc: Exception) -> None:
    code = getattr(exc, "code", "internal-error")
    detail = getattr(exc, "detail", str(exc))
    refuse(code, detail)


# --- Lazy repository imports (self-check only) ------------------------------


def _add_repo_gates_path() -> None:
    gates = str(ROOT / "tests" / "gates")
    if gates not in sys.path:
        sys.path.insert(0, gates)


def load_expected_bindings(profile: str) -> Tuple[Dict[str, Any],
                                                  Dict[str, Any]]:
    _add_repo_gates_path()
    try:
        import phase70_measure
    except Exception as exc:  # pragma: no cover - import failure is fatal
        refuse("gate-import-failed", "phase70_measure: %s" %
               exc.__class__.__name__)
    try:
        return phase70_measure.expected_bindings(profile)
    except Exception as exc:
        convert_gate_error(exc)


def load_build_binding(build_dir: Path) -> Dict[str, str]:
    _add_repo_gates_path()
    try:
        import phase70_measure
    except Exception as exc:  # pragma: no cover - import failure is fatal
        refuse("gate-import-failed", "phase70_measure: %s" %
               exc.__class__.__name__)
    try:
        return phase70_measure.build_binding(build_dir, "build")
    except Exception as exc:
        convert_gate_error(exc)


def parse_fixture_spec(text: str) -> Dict[str, Any]:
    _add_repo_gates_path()
    try:
        import phase70_proof
    except Exception as exc:  # pragma: no cover - import failure is fatal
        refuse("gate-import-failed", "phase70_proof: %s" %
               exc.__class__.__name__)
    try:
        return phase70_proof.parse_fixture_spec(text)
    except Exception as exc:
        convert_gate_error(exc)


def extract_sample(document: Dict[str, Any], label: str,
                   fixture_sha256: str) -> Dict[str, Any]:
    _add_repo_gates_path()
    try:
        import phase70_proof
    except Exception as exc:  # pragma: no cover - import failure is fatal
        refuse("gate-import-failed", "phase70_proof: %s" %
               exc.__class__.__name__)
    try:
        return phase70_proof.extract_sample(document, label, fixture_sha256)
    except Exception as exc:
        convert_gate_error(exc)


def strict_json_bytes(raw: bytes, limit: int, label: str) -> Any:
    _add_repo_gates_path()
    try:
        from phase35_benchmark import BenchError, strict_json_bytes as strict
    except Exception as exc:  # pragma: no cover - import failure is fatal
        refuse("gate-import-failed", "phase35_benchmark: %s" %
               exc.__class__.__name__)
    try:
        return strict(raw, limit, label)
    except BenchError as exc:
        convert_gate_error(exc)


# --- Self-check -------------------------------------------------------------


def run_expected_output(runner: Path, fixture: Path, work: Path,
                        fixture_sha256: str) -> Dict[str, Any]:
    """Run the 20-frame expected-output check and return the validated sample."""
    spec = parse_fixture_spec(
        "id=%s,path=%s,frames=%d,audio-cycles=%d" %
        (PINNED_FIXTURE_ID, fixture, EXPECTED_FRAMES, EXPECTED_AUDIO_CYCLES))
    video_path = work / "expected-output.raw"
    pcm_path = work / "expected-output.pcm"
    for path in (video_path, pcm_path):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            refuse("scratch-unsafe", "%s: %s" % (path.name,
                                                 exc.__class__.__name__))
    argv = [str(runner), "--rom", str(fixture),
            "--cycles", str(spec["budget_cycles"]),
            "--video-output", str(video_path),
            "--audio-output", str(pcm_path),
            "--audio-cycles", str(spec["audio_cycles"])]
    global _ACTIVE_PROCESS
    completed: Optional[subprocess.Popen] = None
    try:
        _ACTIVE_PROCESS = subprocess.Popen(
            argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        completed = _ACTIVE_PROCESS
        stdout, _stderr = _ACTIVE_PROCESS.communicate(timeout=PROCESS_TIMEOUT)
    except subprocess.TimeoutExpired:
        if _ACTIVE_PROCESS is not None:
            _ACTIVE_PROCESS.kill()
        refuse("expected-output-timeout",
               "the runner exceeded %.0fs" % PROCESS_TIMEOUT)
    except OSError as exc:
        refuse("expected-output-launch-failed", exc.__class__.__name__)
    finally:
        _ACTIVE_PROCESS = None
    if completed is None:
        refuse("expected-output-launch-failed", "runner did not start")
    if completed.returncode not in (0, 1):
        refuse("expected-output-exit", "runner exit %d" % completed.returncode)
    try:
        document = strict_json_bytes(stdout, RESULT_LIMIT, "expected output")
    except KitError:
        raise
    if not isinstance(document, dict):
        refuse("expected-output-malformed", "output is not one JSON object")
    if document.get("status") != "TIMEOUT":
        refuse("expected-output-status", "status is %r" %
               (document.get("status"),))
    if document.get("reason") != "cycle-budget":
        refuse("expected-output-reason", "reason is %r" %
               (document.get("reason"),))
    return extract_sample(document, "expected-output", fixture_sha256)


def self_check_command(args: argparse.Namespace) -> int:
    work = Path(args.work)
    ensure_work_dir(work)
    state: Dict[str, Any] = {
        "schema": "gamebloke.deck-kit/1",
        "mode": "self-check",
        "result": "incomplete",
        "step": "start",
        "time_bound_s": args.time_bound,
    }
    partial_path = work / "self-check.json"
    total = 6

    def write_partial(step: str) -> None:
        state["step"] = step
        try:
            atomic_write_json(partial_path, state)
        except OSError as exc:
            refuse("work-unwritable", exc.__class__.__name__)

    def handler(signum: int, _frame: Any) -> None:
        state["result"] = "incomplete"
        state["reason"] = "interrupted"
        try:
            atomic_write_json(partial_path, state)
        except OSError:
            pass
        if _ACTIVE_PROCESS is not None:
            try:
                _ACTIVE_PROCESS.kill()
            except OSError:
                pass
        emit_summary("self-check", state)
        raise SystemExit(128 + signum)

    previous = {}
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            previous[signum] = signal.signal(signum, handler)
        except (ValueError, OSError):
            pass
    try:
        write_partial("validate-runner")
        progress(1, total, "validate runner")
        runner = Path(args.runner)
        lstat_regular(runner, "runner")
        check_private(runner, "runner")
        state["runner_sha256"] = sha256_file(runner)
        write_partial("validate-runner")

        progress(2, total, "validate fixture")
        fixture = Path(args.fixture)
        lstat_regular(fixture, "fixture")
        check_private(fixture, "fixture")
        fixture_sha256 = sha256_file(fixture)
        if fixture_sha256 != PINNED_FIXTURE_SHA256:
            refuse("fixture-digest-mismatch",
                   "fixture SHA-256 differs from the pinned digest")
        state["fixture_sha256"] = fixture_sha256
        write_partial("validate-fixture")

        progress(3, total, "load profile")
        profile = Path(args.profile)
        lstat_regular(profile, "profile")
        check_private(profile, "profile")
        binding, _fast_path = load_expected_bindings(str(profile))
        state["profile_sha256"] = sha256_file(profile)
        state["profile_id"] = binding["id"]
        state["profile_version"] = binding["profile_version"]
        state["bios_provider"] = binding["bios_provider"]
        write_partial("load-profile")

        progress(4, total, "read build")
        build = load_build_binding(Path(args.build_dir))
        state["build_type"] = build["type"]
        state["compiler_id"] = build["compiler_id"]
        state["compiler_version"] = build["compiler_version"]
        write_partial("read-build")

        progress(5, total, "run expected-output check")
        sample = run_expected_output(runner, fixture, work, fixture_sha256)
        matched = (sample["video_sha256"] == EXPECTED_VIDEO_SHA256 and
                   sample["pcm_sha256"] == EXPECTED_PCM_SHA256)
        if not matched:
            refuse("expected-output-mismatch",
                   "the 20-frame video or PCM hash differs from the pinned "
                   "Phase 70 output")
        state["expected_output_matched"] = True
        write_partial("run-expected-output-check")

        progress(6, total, "write result")
        state["result"] = "pass"
        state["step"] = "write-result"
        atomic_write_json(partial_path, state)
        emit_summary("self-check", state)
        return 0
    except KitError as exc:
        state["result"] = "refused"
        state["reason"] = exc.code
        try:
            atomic_write_json(partial_path, state)
        except OSError:
            pass
        print_refusal(exc)
        emit_summary("self-check", state)
        return 2
    finally:
        for signum, prior in previous.items():
            try:
                signal.signal(signum, prior)
            except (ValueError, OSError):
                pass


# --- Build core -------------------------------------------------------------


def resolve_platform_image(docker: str, image: str) -> str:
    """Return the pinned index's linux/amd64 child manifest reference."""
    try:
        completed = subprocess.run(
            [docker, "buildx", "imagetools", "inspect", image,
             "--format", "{{json .}}"],
            capture_output=True, text=True, timeout=120.0, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        refuse("image-unavailable", "%s" % exc.__class__.__name__)
    if completed.returncode != 0:
        tail = (completed.stderr or completed.stdout or "").strip().splitlines()
        refuse("image-unavailable",
               "cannot inspect the pinned image: %s" %
               (tail[-1] if tail else "unknown"))
    try:
        document = json.loads(completed.stdout)
        manifests = document["manifest"]["manifests"]
    except (ValueError, KeyError, TypeError):
        refuse("image-unavailable", "the pinned image index is not readable")
    for entry in manifests:
        platform = entry.get("platform") or {}
        if platform.get("os") == "linux" and \
                platform.get("architecture") == "amd64":
            digest = entry.get("digest")
            if not is_hex64((digest or "").replace("sha256:", "")):
                refuse("image-unavailable",
                       "the amd64 child digest is not a SHA-256")
            name = image.split("@", 1)[0]
            return "%s@%s" % (name, digest)
    refuse("image-unavailable", "the pinned image has no linux/amd64 manifest")


def build_core_command(args: argparse.Namespace) -> int:
    out = Path(args.out)
    check_private(out, "out")
    if out.exists():
        refuse("output-not-empty", "the output directory must not exist")
    try:
        out.mkdir(parents=True)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    docker = shutil.which("docker")
    if docker is None:
        refuse("docker-missing", "docker is not on PATH")
    image = "ubuntu:26.04@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c"
    platform_image = resolve_platform_image(docker, image)
    try:
        inspect = subprocess.run(
            [docker, "image", "inspect", platform_image],
            capture_output=True, text=True, timeout=120.0, check=False)
        if inspect.returncode != 0:
            pull = subprocess.run(
                [docker, "pull", "--platform", "linux/amd64", platform_image],
                capture_output=True, text=True, timeout=1800.0, check=False)
            if pull.returncode != 0:
                refuse("image-unavailable", "the amd64 image cannot be pulled")
        probe = subprocess.run(
            [docker, "run", "--rm", "--platform", "linux/amd64",
             platform_image, "uname", "-m"],
            capture_output=True, text=True, timeout=600.0, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        refuse("image-unavailable", "%s" % exc.__class__.__name__)
    if probe.returncode != 0 or probe.stdout.strip() != "x86_64":
        refuse("qemu-unavailable",
               "linux/amd64 emulation did not report x86_64")
    lane = ROOT / "scripts" / "linux-lane.sh"
    lstat_regular(lane, "linux-lane")
    try:
        completed = subprocess.run(
            ["sh", str(lane), "retain-module", str(out), "gcc"],
            capture_output=True, text=True, timeout=3600.0, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        refuse("build-core-failed", "%s" % exc.__class__.__name__)
    if completed.returncode != 0:
        tail = (completed.stderr or completed.stdout or "").strip().splitlines()
        for line in tail[-10:]:
            print(line, file=sys.stderr, flush=True)
        refuse("build-core-failed", tail[-1] if tail else "lane failed")
    module = out / "gamebloke_libretro.so"
    lstat_regular(module, "module")
    try:
        file_run = subprocess.run(
            ["file", str(module)], capture_output=True, text=True,
            timeout=30.0, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        refuse("file-unavailable", "%s" % exc.__class__.__name__)
    line = file_run.stdout.strip()
    if "ELF 64-bit LSB shared object, x86-64" not in line:
        refuse("core-arch-mismatch",
               "the module is not ELF 64-bit LSB shared object, x86-64")
    atomic_write_bytes(out / "core-arch.txt", (line + "\n").encode("utf-8"))
    print(line)
    return 0


# --- Package ----------------------------------------------------------------


def package_sources(core: Path, fixture: Path) -> List[Tuple[Path, str]]:
    return [
        (KIT_PATH, "deck-qualification.py"),
        (core, "gamebloke_libretro.so"),
        (fixture, "rkanoid-fast-smoke.gba"),
        (ROOT / "tests" / "fixtures" / "rkanoid-homebrew-NOTICE.md",
         "rkanoid-fast-smoke-NOTICE.md"),
        (ROOT / "tests" / "fixtures" / "rkanoid-MIT-LICENSE.txt",
         "rkanoid-fast-smoke-LICENSE.txt"),
    ]


def package_command(args: argparse.Namespace) -> int:
    core = Path(args.core)
    fixture = Path(args.fixture)
    out = Path(args.out)
    lstat_regular(core, "core")
    lstat_regular(fixture, "fixture")
    check_private(core, "core")
    check_private(fixture, "fixture")
    fixture_sha256 = sha256_file(fixture)
    if fixture_sha256 != PINNED_FIXTURE_SHA256:
        refuse("fixture-digest-mismatch",
               "fixture SHA-256 differs from the pinned digest")
    check_private(out, "out")
    if out.exists():
        lstat_directory(out, "out")
        try:
            if any(out.iterdir()):
                refuse("output-not-empty",
                       "the output directory must be empty")
        except OSError as exc:
            refuse("output-unwritable", exc.__class__.__name__)
    else:
        try:
            out.mkdir(parents=True)
        except OSError as exc:
            refuse("output-unwritable", exc.__class__.__name__)
    sources = package_sources(core, fixture)
    for source, _name in sources:
        lstat_regular(source, "package-source")
        check_private(source, "package-source")
    entries: List[str] = []
    for source, name in sources:
        destination = out / name
        try:
            shutil.copyfile(source, destination)
        except OSError as exc:
            refuse("output-unwritable", "%s: %s" %
                   (name, exc.__class__.__name__))
        entries.append("%s  %s" % (sha256_file(destination), name))
    atomic_write_bytes(out / "SHA256SUMS",
                       ("\n".join(entries) + "\n").encode("utf-8"))
    print("deck-qualification: packaged %d files in %s" %
          (len(entries), out.name))
    return 0


# --- Telemetry parsing ------------------------------------------------------


def parse_integer(value: str, label: str, low: int = 0,
                  high: int = MAX_INTEGER) -> int:
    if re.fullmatch(r"[0-9]+", value) is None:
        refuse("telemetry-malformed", "%s is not a decimal integer" % label)
    number = int(value, 10)
    if not low <= number <= high:
        refuse("telemetry-malformed", "%s is outside %d..%d" %
               (label, low, high))
    return number


def parse_telemetry_line(line: str) -> Dict[str, Any]:
    if not line.startswith(TELEMETRY_PREFIX):
        refuse("telemetry-malformed", "line does not start with %s" %
               TELEMETRY_PREFIX)
    tokens = line[len(TELEMETRY_PREFIX):].split()
    if not tokens:
        refuse("telemetry-malformed", "telemetry line has no fields")
    keys: List[str] = []
    values: Dict[str, str] = {}
    for token in tokens:
        if "=" not in token:
            refuse("telemetry-malformed", "field %r has no '='" % token)
        key, value = token.split("=", 1)
        if key not in TELEMETRY_ORDER:
            refuse("telemetry-malformed", "unknown field %r" % key)
        if key in values:
            refuse("telemetry-malformed", "field %r is duplicated" % key)
        keys.append(key)
        values[key] = value
    if "kind" not in values:
        refuse("telemetry-malformed", "kind is missing")
    kind = values["kind"]
    expected = SESSION_KEYS if kind == "session" else WINDOW_KEYS
    if tuple(keys) != expected:
        refuse("telemetry-malformed",
               "fields are not the documented %s order" % kind)
    if values["schema"] != "1":
        refuse("telemetry-malformed", "schema is not 1")
    frames_key = "session_frames" if kind == "session" else "window_frames"
    wall_key = "session_wall_ns" if kind == "session" else "window_wall_ns"
    frames = parse_integer(values[frames_key], frames_key, 1, MAX_INTEGER)
    wall_ns = parse_integer(values[wall_key], wall_key, 1, MAX_INTEGER)
    run_mean_ns = parse_integer(values["run_mean_ns"], "run_mean_ns", 1,
                                MAX_INTEGER)
    fps_milli = parse_integer(values["fps_milli"], "fps_milli", 0,
                              MAX_INTEGER)
    offered = parse_integer(values["audio_offered"], "audio_offered")
    accepted = parse_integer(values["audio_accepted"], "audio_accepted")
    shortfall = parse_integer(values["audio_shortfall"], "audio_shortfall")
    dropped = parse_integer(values["audio_dropped"], "audio_dropped")
    if shortfall != max(0, offered - accepted):
        refuse("telemetry-malformed",
               "audio_shortfall is not offered minus accepted")
    if values["audio_sink"] not in ("batch", "single", "none"):
        refuse("telemetry-malformed", "audio_sink is not batch, single, or none")
    status = values["audio_status"]
    if status not in AUDIO_STATUSES:
        refuse("telemetry-malformed",
               "audio_status is not available, inactive, or unavailable")
    underrun_value = values["audio_underrun_likely"]
    occupancy_value = values["audio_occupancy_min"]
    if underrun_value == "null":
        underrun = None
    else:
        underrun = parse_integer(underrun_value, "audio_underrun_likely")
    if occupancy_value == "null":
        occupancy = None
    else:
        occupancy = parse_integer(occupancy_value, "audio_occupancy_min", 0, 100)
    if status == "available":
        if underrun is None or occupancy is None:
            refuse("audio-status-inconsistent",
                   "available audio must carry numeric underrun and occupancy")
    else:
        if underrun is not None or occupancy is not None:
            refuse("audio-status-inconsistent",
                   "%s audio must carry null underrun and occupancy" % status)
    return {
        "kind": kind,
        "frames": frames,
        "wall_ns": wall_ns,
        "run_mean_ns": run_mean_ns,
        "fps_milli": fps_milli,
        "audio_status": status,
        "audio_underrun_likely": underrun,
        "audio_occupancy_min": occupancy,
    }


def derive_rates(frames: int, wall_ns: int) -> Tuple[int, str, str]:
    fps_milli = frames * 1000000 // max(1, wall_ns // 1000000)
    guest_fps = frames * 1_000_000_000.0 / wall_ns
    realtime_ratio = (
        (frames * FRAME_CYCLES / float(REALTIME_CYCLES_PER_SECOND)) /
        (wall_ns / 1_000_000_000.0))
    return fps_milli, "%.3f" % guest_fps, "%.3f" % realtime_ratio


def finish_line_decision(status: str, underrun: Optional[int],
                         guest_fps_text: str) -> str:
    if status != "available":
        return "unmeasured"
    if underrun is None:
        return "unmeasured"
    if underrun > 0:
        return "no"
    if float(guest_fps_text) >= FINISH_LINE_FPS:
        return "yes"
    return "no"


def find_telemetry_lines(text: str) -> List[str]:
    return [line for line in text.splitlines()
            if line.startswith(TELEMETRY_PREFIX)]


def single_session_line(text: str) -> Dict[str, Any]:
    sessions = []
    for line in find_telemetry_lines(text):
        parsed = parse_telemetry_line(line)
        if parsed["kind"] == "session":
            sessions.append(parsed)
    if not sessions:
        refuse("session-line-missing", "no kind=session telemetry line")
    if len(sessions) > 1:
        refuse("session-line-multiple", "more than one kind=session line")
    return sessions[0]


def read_log_text(path: Path) -> str:
    lstat_regular(path, "log")
    if path.stat().st_size > LOG_LIMIT:
        refuse("log-too-large", "log exceeds %d bytes" % LOG_LIMIT)
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def log_core_version(text: str) -> str:
    match = re.search(r'\[Core\] Version: "([^"]+)"', text)
    if match is None:
        refuse("core-version-missing", "the RetroArch log has no core version")
    value = match.group(1).strip()
    if not value.startswith(EXPECTED_CORE_VERSION):
        refuse("core-version-mismatch",
               "core version does not start with %s" % EXPECTED_CORE_VERSION)
    return value


def log_retroarch_version(text: str) -> str:
    match = re.search(r"\[INFO\] Version: ([^\r\n]+)", text)
    if match is None:
        return "unknown"
    return match.group(1).strip()


def deck_model() -> str:
    path = Path("/sys/devices/virtual/dmi/id/product_name")
    try:
        if path.is_file() and not path.is_symlink():
            return path.read_text(encoding="utf-8", errors="replace").strip() \
                or "unknown"
    except OSError:
        pass
    return "unknown"


def steamos_version() -> str:
    path = Path("/etc/os-release")
    try:
        if not path.is_file() or path.is_symlink():
            return "unknown"
        for line in path.read_text(encoding="utf-8",
                                   errors="replace").splitlines():
            if line.startswith("VERSION_ID="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                return value or "unknown"
    except OSError:
        pass
    return "unknown"


def session_fields(session: Dict[str, Any], kit_sha: str, core_sha: str,
                   core_version: str, fixture_sha: str, retroarch: str,
                   model: str, steamos: str, time_bound: int,
                   result: str = "pass") -> Dict[str, Any]:
    fps_milli, guest_fps, realtime_ratio = derive_rates(
        session["frames"], session["wall_ns"])
    if fps_milli != session["fps_milli"]:
        refuse("fps-mismatch",
               "the session fps_milli disagrees with frames and wall_ns")
    decision = finish_line_decision(
        session["audio_status"], session["audio_underrun_likely"], guest_fps)
    return {
        "result": result,
        "kit_sha256": kit_sha,
        "core_sha256": core_sha,
        "core_version": core_version,
        "fixture_id": PINNED_FIXTURE_ID,
        "fixture_sha256": fixture_sha,
        "profile": EXPECTED_PROFILE,
        "hle_services": ",".join(EXPECTED_HLE_SERVICES),
        "schedule": EXPECTED_SCHEDULE,
        "frames": session["frames"],
        "wall_ns": session["wall_ns"],
        "fps_milli": fps_milli,
        "guest_fps": guest_fps,
        "realtime_ratio": realtime_ratio,
        "audio_status": session["audio_status"],
        "audio_underrun_likely": (
            "null" if session["audio_underrun_likely"] is None
            else session["audio_underrun_likely"]),
        "audio_occupancy_min": (
            "null" if session["audio_occupancy_min"] is None
            else session["audio_occupancy_min"]),
        "finish_line": FINISH_LINE,
        "finish_line_met": decision,
        "retroarch_version": retroarch,
        "deck_model": model,
        "steamos_version": steamos,
        "time_bound_s": time_bound,
    }


# --- Deck run ---------------------------------------------------------------


def require_binding_constants() -> None:
    constants = (
        ("PINNED_FIXTURE_ID", PINNED_FIXTURE_ID),
        ("PINNED_FIXTURE_SHA256", PINNED_FIXTURE_SHA256),
        ("EXPECTED_PROFILE", EXPECTED_PROFILE),
        ("EXPECTED_PROFILE_ID", EXPECTED_PROFILE_ID),
        ("EXPECTED_BIOS_PROVIDER", EXPECTED_BIOS_PROVIDER),
        ("EXPECTED_HLE_SERVICES", EXPECTED_HLE_SERVICES),
        ("EXPECTED_SCHEDULE", EXPECTED_SCHEDULE),
        ("EXPECTED_CORE_VERSION", EXPECTED_CORE_VERSION),
    )
    for name, value in constants:
        if not value:
            refuse("binding-constant-empty", "%s is empty" % name)


def write_retroarch_config(work: Path) -> Path:
    directories = {
        "savefile_directory": work / "saves",
        "savestate_directory": work / "states",
        "system_directory": work / "system",
        "screenshot_directory": work / "screenshots",
        "cache_directory": work / "cache",
    }
    for directory in directories.values():
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            refuse("work-unwritable", "%s: %s" %
                   (directory.name, exc.__class__.__name__))
    log_path = work / "retroarch.log"
    lines = [
        'log_to_file = "true"',
        'log_path = "%s"' % log_path,
        'log_verbosity = "true"',
        'network_cmd_enable = "true"',
        'network_cmd_port = "%d"' % COMMAND_INTERFACE_PORT,
        'network_remote_enable = "true"',
        'network_remote_base_port = "%d"' % REMOTE_RETROPAD_PORT,
        'audio_mute = "false"',
        'gamebloke_hle = "%s"' % EXPECTED_PROFILE,
    ]
    for key in sorted(directories):
        lines.append('%s = "%s"' % (key, directories[key]))
    config = work / "retroarch.cfg"
    atomic_write_bytes(config, ("\n".join(lines) + "\n").encode("utf-8"))
    return config


def connect_command(deadline: float) -> socket.socket:
    while time.monotonic() < deadline:
        try:
            return socket.create_connection(
                ("127.0.0.1", COMMAND_INTERFACE_PORT), timeout=0.5)
        except OSError:
            time.sleep(0.05)
    refuse("command-interface-unreachable",
           "127.0.0.1:%d did not accept a connection" %
           COMMAND_INTERFACE_PORT)


def send_remote_pad() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for _name, joypad_id in RETRO_PAD_ORDER:
            packet = struct.pack("<IIIIH", 0, RETRO_DEVICE_JOYPAD, 0,
                                 joypad_id, 1)
            sock.sendto(packet, ("127.0.0.1", REMOTE_RETROPAD_PORT))
            time.sleep(0.05)
            packet = struct.pack("<IIIIH", 0, RETRO_DEVICE_JOYPAD, 0,
                                 joypad_id, 0)
            sock.sendto(packet, ("127.0.0.1", REMOTE_RETROPAD_PORT))
            time.sleep(0.05)
    finally:
        sock.close()


def wait_for_window(log_path: Path, frames: int, deadline: float) -> None:
    total = 0
    while time.monotonic() < deadline:
        try:
            text = log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            time.sleep(0.05)
            continue
        total = 0
        for line in find_telemetry_lines(text):
            try:
                parsed = parse_telemetry_line(line)
            except KitError:
                continue
            if parsed["kind"] == "window":
                total += parsed["frames"]
        if total >= frames:
            return
        time.sleep(0.05)


def wait_for_session(log_path: Path, deadline: float) -> str:
    while time.monotonic() < deadline:
        try:
            text = log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            time.sleep(0.05)
            continue
        sessions = [line for line in find_telemetry_lines(text)
                    if "kind=session" in line.split()]
        if len(sessions) > 1:
            refuse("session-line-multiple", "more than one kind=session line")
        if sessions:
            return text
        time.sleep(0.05)
    refuse("session-line-missing", "no kind=session telemetry line")


def deck_command(args: argparse.Namespace) -> int:
    global _ACTIVE_PROCESS
    work = Path(args.work)
    ensure_work_dir(work)
    state: Dict[str, Any] = {
        "schema": "gamebloke.deck-kit/1",
        "mode": "deck",
        "result": "incomplete",
        "step": "start",
        "time_bound_s": args.time_bound,
    }
    partial_path = work / "deck.json"
    total = 10

    def write_partial(step: str) -> None:
        state["step"] = step
        try:
            atomic_write_json(partial_path, state)
        except OSError as exc:
            refuse("work-unwritable", exc.__class__.__name__)

    def handler(signum: int, _frame: Any) -> None:
        state["result"] = "incomplete"
        state["reason"] = "interrupted"
        try:
            atomic_write_json(partial_path, state)
        except OSError:
            pass
        if _ACTIVE_PROCESS is not None:
            try:
                _ACTIVE_PROCESS.kill()
            except OSError:
                pass
        emit_summary("deck", state)
        raise SystemExit(128 + signum)

    previous = {}
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            previous[signum] = signal.signal(signum, handler)
        except (ValueError, OSError):
            pass
    try:
        require_binding_constants()

        progress(1, total, "validate kit")
        kit = Path(KIT_PATH)
        lstat_regular(kit, "kit")
        check_private(kit, "kit")
        kit_sha256 = sha256_file(kit)
        sums = read_sha256sums(kit.parent / "SHA256SUMS")
        if sums.get(kit.name) != kit_sha256:
            refuse("kit-digest-mismatch",
                   "the kit script digest differs from SHA256SUMS")
        state["kit_sha256"] = kit_sha256
        write_partial("validate-kit")

        progress(2, total, "validate core")
        core = Path(args.core)
        lstat_regular(core, "core")
        check_private(core, "core")
        core_sha256 = sha256_file(core)
        if core_sha256 != args.expect_core_sha256:
            refuse("core-digest-mismatch",
                   "core SHA-256 differs from --expect-core-sha256")
        if sums.get(core.name) != core_sha256:
            refuse("core-digest-mismatch",
                   "core SHA-256 differs from SHA256SUMS")
        state["core_sha256"] = core_sha256
        write_partial("validate-core")

        progress(3, total, "validate fixture")
        fixture = Path(args.fixture)
        lstat_regular(fixture, "fixture")
        check_private(fixture, "fixture")
        fixture_sha256 = sha256_file(fixture)
        if fixture_sha256 != PINNED_FIXTURE_SHA256:
            refuse("fixture-digest-mismatch",
                   "fixture SHA-256 differs from the pinned digest")
        if sums.get(fixture.name) != fixture_sha256:
            refuse("fixture-digest-mismatch",
                   "fixture SHA-256 differs from SHA256SUMS")
        state["fixture_sha256"] = fixture_sha256
        write_partial("validate-fixture")

        progress(4, total, "validate binding")
        if args.frames < DECK_MIN_FRAMES:
            refuse("frames-below-minimum",
                   "the frame target must be at least %d" % DECK_MIN_FRAMES)
        if args.time_bound < 1:
            refuse("time-bound-invalid", "the time bound must be positive")
        state["profile"] = EXPECTED_PROFILE
        state["hle_services"] = ",".join(EXPECTED_HLE_SERVICES)
        state["schedule"] = EXPECTED_SCHEDULE
        state["frames"] = args.frames
        state["time_bound_s"] = args.time_bound
        write_partial("validate-binding")

        progress(5, total, "write config")
        if not is_loopback_available():
            refuse("loopback-unavailable", "no loopback interface is present")
        config = write_retroarch_config(work)
        log_path = work / "retroarch.log"
        write_partial("write-config")

        progress(6, total, "launch retroarch")
        retroarch = Path(args.retroarch)
        lstat_regular(retroarch, "retroarch")
        check_private(retroarch, "retroarch")
        try:
            _ACTIVE_PROCESS = subprocess.Popen(
                [str(retroarch), "--config", str(config), "-L", str(core),
                 str(fixture)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            refuse("retroarch-launch-failed", exc.__class__.__name__)
        write_partial("launch-retroarch")

        progress(7, total, "connect command interface")
        deadline = time.monotonic() + min(5.0, max(1.0, args.time_bound))
        connection = connect_command(deadline)
        write_partial("connect-command-interface")

        progress(8, total, "send input")
        send_remote_pad()
        write_partial("send-input")

        progress(9, total, "collect telemetry")
        collect_deadline = time.monotonic() + max(1.0, args.time_bound)
        wait_for_window(log_path, args.frames, collect_deadline)
        try:
            connection.sendall(b"QUIT\n")
        except OSError:
            pass
        finally:
            try:
                connection.close()
            except OSError:
                pass
        session_deadline = time.monotonic() + min(10.0,
                                                  max(1.0, args.time_bound))
        text = wait_for_session(log_path, session_deadline)
        session = single_session_line(text)
        core_version = log_core_version(text)
        retroarch_version = log_retroarch_version(text)
        fields = session_fields(
            session, kit_sha256, core_sha256, core_version, fixture_sha256,
            retroarch_version, deck_model(), steamos_version(),
            args.time_bound)
        state.update(fields)
        write_partial("collect-telemetry")

        progress(10, total, "write result")
        state["result"] = "pass"
        state["step"] = "write-result"
        atomic_write_json(partial_path, state)
        emit_summary("deck", fields)
        return 0
    except KitError as exc:
        state["result"] = "refused"
        state["reason"] = exc.code
        try:
            atomic_write_json(partial_path, state)
        except OSError:
            pass
        print_refusal(exc)
        emit_summary("deck", state)
        return 2
    finally:
        if _ACTIVE_PROCESS is not None:
            try:
                _ACTIVE_PROCESS.terminate()
                _ACTIVE_PROCESS.wait(timeout=5.0)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    _ACTIVE_PROCESS.kill()
                except OSError:
                    pass
            _ACTIVE_PROCESS = None
        for signum, prior in previous.items():
            try:
                signal.signal(signum, prior)
            except (ValueError, OSError):
                pass


# --- Rehearse ---------------------------------------------------------------


def package_digests(package: Path) -> Tuple[str, str, str]:
    lstat_directory(package, "package")
    allowed = {
        "deck-qualification.py",
        "gamebloke_libretro.so",
        "rkanoid-fast-smoke.gba",
        "rkanoid-fast-smoke-NOTICE.md",
        "rkanoid-fast-smoke-LICENSE.txt",
        "SHA256SUMS",
    }
    try:
        present = {entry.name for entry in package.iterdir()}
    except OSError as exc:
        refuse("package-unreadable", exc.__class__.__name__)
    if present != allowed:
        refuse("package-allowlist",
               "the package does not contain exactly the allowlisted files")
    sums = read_sha256sums(package / "SHA256SUMS")
    if set(sums) != allowed - {"SHA256SUMS"}:
        refuse("package-allowlist", "SHA256SUMS does not cover the package")
    for name, digest in sums.items():
        actual = sha256_file(package / name)
        if actual != digest:
            refuse("package-digest-mismatch",
                   "%s differs from its SHA256SUMS entry" % name)
    return (sums["deck-qualification.py"], sums["gamebloke_libretro.so"],
            sums["rkanoid-fast-smoke.gba"])


def rehearse_command(args: argparse.Namespace) -> int:
    log = Path(args.log)
    text = read_log_text(log)
    if args.package is not None:
        kit_sha, core_sha, fixture_sha = package_digests(Path(args.package))
    else:
        kit_sha = core_sha = fixture_sha = "unknown"
    session = single_session_line(text)
    core_version = log_core_version(text)
    retroarch_version = log_retroarch_version(text)
    fields = session_fields(
        session, kit_sha, core_sha, core_version, fixture_sha,
        retroarch_version, "unknown", "unknown", args.time_bound)
    if args.expect_finish_line is not None and \
            fields["finish_line_met"] != args.expect_finish_line:
        refuse("finish-line-mismatch",
               "the rehearsal decided %s, not %s" %
               (fields["finish_line_met"], args.expect_finish_line))
    if args.block is not None:
        block_path = Path(args.block)
        check_private(block_path, "block")
        lines = [SUMMARY_HEADER, "mode: deck"]
        for key in DECK_SUMMARY_FIELDS:
            value = fields[key]
            if key == "result":
                value = str(value).upper()
            if isinstance(value, bool):
                value = "true" if value else "false"
            lines.append("%s: %s" % (key, value))
        lines.append(SUMMARY_FOOTER)
        atomic_write_bytes(block_path,
                           ("\n".join(lines) + "\n").encode("utf-8"))
    emit_summary("deck", fields)
    return 0


# --- Parser -----------------------------------------------------------------


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        refuse("arguments-invalid", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="deck-qualification.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)

    self_check = sub.add_parser(
        "self-check", help="validate the Mac-side kit inputs")
    self_check.add_argument("--runner", required=True)
    self_check.add_argument("--build-dir", required=True)
    self_check.add_argument("--fixture", required=True)
    self_check.add_argument("--profile", required=True)
    self_check.add_argument("--work", required=True)
    self_check.add_argument("--time-bound", type=int,
                            default=SELF_CHECK_DEFAULT_TIME_BOUND)

    build_core = sub.add_parser(
        "build-core", help="build the Linux x86-64 libretro module")
    build_core.add_argument("--out", required=True)

    package = sub.add_parser(
        "package", help="copy the Deck package allowlist and SHA256SUMS")
    package.add_argument("--core", required=True)
    package.add_argument("--fixture", required=True)
    package.add_argument("--out", required=True)

    deck = sub.add_parser("deck", help="run the Deck session")
    deck.add_argument("--core", required=True)
    deck.add_argument("--expect-core-sha256", required=True)
    deck.add_argument("--fixture", required=True)
    deck.add_argument("--work", required=True)
    deck.add_argument("--retroarch", default="/app/bin/retroarch")
    deck.add_argument("--frames", type=int, default=DECK_DEFAULT_FRAMES)
    deck.add_argument("--time-bound", type=int,
                      default=DECK_DEFAULT_TIME_BOUND)

    rehearse = sub.add_parser(
        "rehearse", help="parse a canned telemetry log without launching")
    rehearse.add_argument("--log", required=True)
    rehearse.add_argument("--package", default=None)
    rehearse.add_argument("--block", default=None)
    rehearse.add_argument("--expect-finish-line", default=None,
                          choices=("yes", "no", "unmeasured"))
    rehearse.add_argument("--time-bound", type=int,
                          default=DECK_DEFAULT_TIME_BOUND)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "self-check":
            return self_check_command(args)
        if args.command == "build-core":
            return build_core_command(args)
        if args.command == "package":
            return package_command(args)
        if args.command == "deck":
            return deck_command(args)
        if args.command == "rehearse":
            return rehearse_command(args)
        refuse("arguments-invalid", "subcommand not available: %s" %
               (args.command,))
    except KitError as exc:
        print_refusal(exc)
        return 2
    except BrokenPipeError:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
