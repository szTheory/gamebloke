#!/usr/bin/env python3
"""Phase 72 self-validating Deck qualification kit.

One executable path with five subcommands:

* ``self-check`` validates the Mac-side inputs (runner, fixture digest, profile,
  build flags, and the pinned Phase 70 video/PCM outputs) before printing one
  summary block. It never launches RetroArch.
* ``build-core`` builds the Linux x86-64 libretro module through the pinned
  ``scripts/linux-lane.sh`` ``retain-module`` mode and records the ``file``
  architecture.
* ``package`` copies exactly the kit script, the canonical
  ``workload-manifest.txt``, the core, the ``.gba`` fixture, the two renamed
  notices, and a ``SHA256SUMS`` manifest. The Phase 75 Deck shape adds the
  static ``gamebloke-run``, the packaged ``agb-hle.json`` profile, the
  container-written ``build-binding.json``, and a generated
  ``profile-binding.json``; every file is refused when it is outside the
  allowlist or carries a host path.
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
import ctypes
import hashlib
import json
import math
import os
import platform
import re
import resource
import secrets
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from fractions import Fraction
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
# The HLE service bit table, pinned to include/gamebloke/gamebloke.h. The gate
# asserts this table against the tracked header; do not infer the mask from the
# service-list order alone.
HLE_SERVICE_BITS = (
    ("cpuset", 0),
    ("cpufastset", 1),
    ("halt", 2),
    ("intrwait", 3),
    ("vblankintrwait", 4),
    ("irq", 5),
    ("div", 6),
    ("sqrt", 7),
    ("lz77uncompvram", 8),
    ("registerramreset", 9),
    ("haltcnt", 10),
    ("rluncompvram", 11),
    ("rluncompwram", 12),
    ("lz77uncompwram", 13),
    ("huffuncomp", 14),
)


def expected_hle_mask() -> int:
    """The profile-derived HLE mask: the sum of the expected service bits."""
    bits = dict(HLE_SERVICE_BITS)
    return sum(1 << bits[name] for name in EXPECTED_HLE_SERVICES)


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

# The measured host block, in summary order. It replaces the runtime-scoped
# ``steamos_version`` with host-scoped fields: the host OS from
# ``/run/host/os-release``, the kernel, the measured PSI/load/CPU-wall signals,
# the session mode, the power source, the refresh rate, and the Flatpak identity.
# Every mode records it, so a rehearsal or control still says what the host was.
HOST_RECORD_FIELDS = (
    "host_os_id",
    "host_os_version",
    "kernel_release",
    "psi_cpu_some_avg10",
    "load_norm_min",
    "load_norm_median",
    "load_norm_max",
    "load_norm_spread",
    "kit_cpu_wall",
    "session_mode",
    "power_source",
    "refresh_hz",
    "flatpak_ref",
    "flatpak_commit",
    # The CPU frequency, governor, and power profile are measured host state
    # added in Phase 75 (PROF-03). An absent probe records ``unavailable``,
    # never a fabricated zero.
    "scaling_governor",
    "scaling_cur_freq_mhz",
    "power_profile",
)

# The one summary field order shared by the deck qualification path and
# validate-result. Control and rehearsal have their own observation-only sets so
# they can never carry a verdict.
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
    "workload_id",
    "frames",
    "wall_ns",
    "fps_milli",
    "guest_fps",
    "realtime_ratio",
    "input_timeline_sha256",
    "qualification",
    "build_id",
    "rom_sha256",
    "hle_mask",
    "guest_cycles",
    "guest_instructions",
    "semantic_digest",
    "session_source",
    "pacing",
    "audio_driver",
    # The four counters and the sink are measured-window totals in a
    # qualification record, so the record states which run supports the claim.
    "audio_sink",
    "audio_offered",
    "audio_accepted",
    "audio_shortfall",
    "audio_dropped",
    "audio_latency",
    "measured_frames",
    "measured_cycles",
    "measured_wall_ns",
    "window_ratio",
    "window_verdict",
    "decision_rule",
    "audio_status",
    "audio_underrun_likely",
    "audio_occupancy_min",
    "retroarch_version",
    "deck_model",
) + HOST_RECORD_FIELDS + (
    "time_bound_s",
    "run_nonce",
    "pacing_options_sha256",
)

# A control run observes; it can never carry a verdict field.
CONTROL_SUMMARY_FIELDS = (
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
    # A control records the session totals it observed; it carries no verdict.
    "audio_sink",
    "audio_offered",
    "audio_accepted",
    "audio_shortfall",
    "audio_dropped",
    "retroarch_version",
    "deck_model",
) + HOST_RECORD_FIELDS + (
    "time_bound_s",
    "video_driver",
    "input_driver",
    "audio_driver",
    "audio_latency",
    "session_source",
)

# A rehearsal renders observations only, with no verdict-shaped fields.
REHEARSAL_SUMMARY_FIELDS = (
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
    "audio_sink",
    "audio_offered",
    "audio_accepted",
    "audio_shortfall",
    "audio_dropped",
) + HOST_RECORD_FIELDS + (
    "session_source",
)

# An observation-only run records the same host-independent identity and the
# measured-window audio evidence but can never carry a verdict: it is the deck
# field set minus the three verdict-shaped fields.
OBSERVATION_SUMMARY_FIELDS = tuple(
    key for key in DECK_SUMMARY_FIELDS
    if key not in ("window_verdict", "decision_rule", "qualification"))

# The three-run combination block. It carries no single-run verdict field.
COMBINED_SUMMARY_FIELDS = (
    "result",
    "workload_id",
    "runs",
    "decision_rule",
    "verdict",
    "window_ratio_min",
    "window_ratio_median",
    "window_ratio_max",
    "measured_cycles_min",
    "measured_cycles_median",
    "measured_cycles_max",
    "measured_wall_ns_min",
    "measured_wall_ns_median",
    "measured_wall_ns_max",
    "pacing",
    "input_timeline_sha256",
    "qualification",
)

# The D1 decision rule: an exact integer comparison of accumulated master
# cycles against CLOCK_MONOTONIC nanoseconds over a measured window.
DECISION_RULE = "master-cycles-vs-monotonic-window-v1"
MASTER_CLOCK_HZ = 16_777_216
WINDOW_FRAMES = 300
MEASURED_WINDOW_FRAMES = 900
MEASURED_DISCARD_FRAMES = 300
MEASURED_MIN_FRAMES = 1200
COMPARABILITY_FRAMES = 600
# The pinned public fixture's canonical input timeline digest (Plan 01).
EXPECTED_INPUT_TIMELINE_SHA256 = (
    "a7a83f87f4ed4e022ed063056f746d28b0e2fc81426ad3e27ef78be644735e30")
PACING_LABELS = ("uncapped", "vsync-paced", "audio-paced")

# The pinned performance-relevant frontend options. Numeric values are integers
# so the config readback and the classifier agree; Plan 03 writes and reads
# them back.
PERFORMANCE_OPTIONS = (
    ("video_vsync", "false"),
    ("video_hard_sync", "false"),
    ("video_swap_interval", 0),
    ("video_frame_delay", 0),
    ("video_threaded", "false"),
    ("fastforward_ratio", 0),
    ("run_ahead_enabled", "false"),
    ("rewind_enable", "false"),
    ("savestate_auto_save", "false"),
    ("audio_sync", "false"),
    ("audio_rate_control", "false"),
    ("pause_nonactive", "false"),
    ("audio_latency", 64),
)
PACING_OFF_FLAGS = (
    "video_vsync",
    "video_hard_sync",
    "video_threaded",
    "run_ahead_enabled",
    "rewind_enable",
    "savestate_auto_save",
    "audio_sync",
    "audio_rate_control",
    "pause_nonactive",
)
PACING_ZERO_FIELDS = ("video_swap_interval", "video_frame_delay",
                      "fastforward_ratio")
WORKLOAD_DOMAIN = "gamebloke-workload-1"
# The canonical workload identity inputs. The tracked
# contracts/workload-manifest.txt (or the copy packaged beside this kit) is the
# authority; these keys and their order are the strict parse contract.
MANIFEST_KEYS = (
    "fixture_id",
    "fixture_sha256",
    "profile",
    "hle_services",
    "hle_mask",
    "schedule",
    "input_timeline_sha256",
    "frame_cycles",
    "build_id",
)
MANIFEST_LIMIT = 64 * 1024

# The durable build recipe. The tracked contracts/build-recipe.txt is written by
# scripts/write-build-recipe.py from a clean tree and verified here; the key
# order is the strict parse contract.
RECIPE_DOMAIN = "gamebloke-build-recipe-1"
RECIPE_KEYS = (
    "recipe_domain",
    "source_revision",
    "source_state",
    "dirty_diff_sha256",
    "host_class",
    "build_type",
    "compiler_id",
    "compiler_version",
    "c_flags",
    "c_flags_release",
    "image_index_digest",
    "kit_sha256",
    "build_id",
    "rebuild_command",
)
RECIPE_LIMIT = 64 * 1024
REBUILD_COMMAND = (
    "cmake --preset ci && cmake --build --preset ci --target "
    "gamebloke_libretro gamebloke-run")
RECIPE_BUILD_ID_RE = re.compile(r"^[^+]+\+g([0-9a-f]{12})\.s[0-9a-f]{12}$")
LANE_IMAGE_RE = re.compile(r"GBL_LINUX_IMAGE=[^\n]*@sha256:([0-9a-f]{64})")
RECIPE_IMAGE_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

UNMEASURED_MISSING_SESSION = "unmeasured-missing-session"
UNMEASURED_SHORT_SESSION = "unmeasured-short-session"
UNMEASURED_HOST_CONTENDED = "unmeasured-host-contended"
# The pre-declared idle thresholds. ``idle_verdict`` compares the raw sample
# against these, so a value above a threshold cannot pass by formatting.
IDLE_PSI_MAX = 5.0
IDLE_LOAD_MAX = 1.0
IDLE_KIT_CPU_WALL_MAX = 0.25
UNMEASURED_CODES = (
    "unmeasured-missing-session",
    "unmeasured-short-session",
    "unmeasured-timeline-mismatch",
    "unmeasured-option-missing",
    "unmeasured-pacing",
    "unmeasured-session-source",
    "unmeasured-host-contended",
)

FRAME_CYCLES = 280896
REALTIME_CYCLES_PER_SECOND = 16777216

SUMMARY_HEADER = "===== DECK QUALIFICATION SUMMARY ====="
SUMMARY_FOOTER = "====================================="

DECK_MIN_FRAMES = 600
DECK_DEFAULT_FRAMES = 1200
DECK_DEFAULT_TIME_BOUND = 600
DECK_DEFAULT_AUDIO_DRIVER = "pulse"
SELF_CHECK_DEFAULT_TIME_BOUND = 180

# --- Headless headroom constants -------------------------------------------
#
# The headless replay is the same scripted-play workload the Deck session uses,
# measured on this development Mac. It records a characterization receipt; it
# never turns the finish line into a threshold or a speed verdict.
HEADROOM_SCHEMA = "gamebloke.phase72-headroom/1"
# The Phase 75 Deck headless receipt. It keeps the same binding and guest-work
# proof as the Mac headroom receipt but measures the runner's own loop span
# with a 60-frame discard over a 960-frame budget.
DECK_HEADLESS_SCHEMA = "gamebloke.phase75-deck-headless/1"
HEADLESS_DEFAULT_FRAMES = 600
HEADLESS_MEASURED_DISCARD_FRAMES = 60
HEADLESS_DECK_FRAMES = 960
HEADLESS_DEFAULT_RUNS = 3
HEADLESS_MIN_RUNS = 1
HEADLESS_MAX_RUNS = 12
HEADLESS_DEFAULT_TIME_BOUND = 300
HEADROOM_FINISH_LINE_RATIO = 1.2
HEADROOM_SCHEDULE_LABEL = "start=5:3,a=8:2,right=10:2"
# The Phase 69 Start/A/Right schedule as cycle-based input events: a neutral
# start, Start at run 5, A at run 8, Right at run 10, and a release at run 12.
HEADROOM_EVENTS = (
    "0 0",
    "1404480 8",
    "2247168 1",
    "2808960 16",
    "3360672 0",
)
# The runner hashes the parsed events with this domain prefix; see
# gbl_runner_input_timeline_digest in runner/run.c.
HEADROOM_EVENTS_DOMAIN = b"gamebloke-input-timeline-1"
HEADLESS_LOAD_CONDITION = (
    "otherwise-idle development Mac; one measurement session; "
    "no concurrent build or test process")
HEADROOM_CEILING = {
    "kind": "characterization",
    "speed_verdict": None,
    "threshold": None,
    "real_time_claim": False,
    "audio_quality_claim": False,
    "presentation_claim": False,
    "compatibility_claim": False,
}
HEADROOM_NOT_MEASURED = (
    {"id": "deck",
     "reason": "the owner Deck is a different host; this receipt is not a "
               "Deck measurement"},
    {"id": "other-hosts",
     "reason": "one development Mac arm64 host; arm64 and x86_64 numbers are "
               "never pooled"},
    {"id": "commercial-titles",
     "reason": "only the bundled MIT-licensed rkanoid fixture is measured"},
    {"id": "audio-content",
     "reason": "audio content and audio quality are not measured"},
    {"id": "subjective-playability",
     "reason": "the input is scripted; no human play session or feel is "
               "claimed"},
    {"id": "no-speed-verdict",
     "reason": "no threshold or speed verdict; the finish line is a recorded "
               "observation"},
)
HEADROOM_RECEIPT_LIMIT = 4 * 1024 * 1024
CREATED_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

# Receipt key sets. The validator refuses any key outside these sets.
HEADROOM_TOP_KEYS = frozenset((
    "schema", "status", "created_utc", "binding", "runs", "stats",
    "headroom", "ceiling", "not_measured", "error"))
HEADROOM_BINDING_KEYS = frozenset((
    "host", "build", "fixture", "profile", "fast_path", "schedule",
    "input_script", "load_condition", "runner_sha256"))
HEADROOM_HOST_KEYS = frozenset(("system", "release", "machine", "cpu_model"))
HEADROOM_BUILD_KEYS = frozenset((
    "type", "compiler_id", "compiler_version", "c_flags", "c_flags_release"))
HEADROOM_FIXTURE_KEYS = frozenset((
    "id", "sha256", "bytes", "frames", "budget_cycles"))
HEADROOM_PROFILE_KEYS = frozenset((
    "profile", "id", "profile_version", "bios_provider"))
HEADROOM_FAST_PATH_KEYS = frozenset(("cpu_path", "hle_services"))
HEADROOM_SCHEDULE_KEYS = frozenset(("label", "events", "digest"))
HEADROOM_INPUT_SCRIPT_KEYS = frozenset(("sha256", "lines"))
HEADROOM_RUN_KEYS = frozenset((
    "elapsed_ns", "cycles", "instructions", "frame_epoch", "semantic_state",
    "termination", "guest_fps", "realtime_ratio", "budget_cycles",
    "reported_bios_provider", "reported_contract_version",
    "measured_cycles", "measured_wall_ns", "warmup_frames", "core_ratio_deck"))
HEADROOM_STATS_KEYS = frozenset(("guest_fps", "realtime_ratio"))
HEADROOM_STAT_KEYS = frozenset(("min", "median", "max", "spread"))
DECK_STATS_KEYS = frozenset(("min", "median", "max", "spread"))
DECK_STATS_TOP_KEYS = frozenset(("core_ratio_deck",
                                 "median_core_ratio_deck"))
DECK_RUN_KEYS = frozenset((
    "measured_cycles", "measured_wall_ns", "warmup_frames", "core_ratio_deck",
    "cycles", "instructions", "frame_epoch", "semantic_state", "termination",
    "budget_cycles", "reported_bios_provider", "reported_contract_version"))
DECK_HEADLESS_TOP_KEYS = frozenset((
    "schema", "status", "created_utc", "binding", "runs", "stats",
    "ceiling", "not_measured", "error"))
HEADROOM_HEADROOM_KEYS = frozenset((
    "median_realtime_ratio", "finish_line_ratio", "meets_finish_line"))
HEADROOM_CEILING_KEYS = frozenset(HEADROOM_CEILING)
HEADROOM_NOT_MEASURED_KEYS = frozenset(("id", "reason"))


# Remote RetroPad is the libretro joypad protocol, not the GBA key mask.
RETRO_DEVICE_JOYPAD = 1
RETRO_DEVICE_ID_JOYPAD_B = 0
RETRO_PAD_ORDER = (
    ("start", 3),
    ("a", 8),
    ("right", 7),
)

RESULT_LIMIT = 4 * 1024 * 1024
LOG_LIMIT = 16 * 1024 * 1024
FIXTURE_LIMIT = 64 * 1024 * 1024
MAX_INTEGER = 10 ** 15
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SHA256SUMS_RE = re.compile(r"^([0-9a-f]{64})  (.+)$")
NONCE_RE = re.compile(r"^[0-9a-f]{32}$")
DRIVER_RE = re.compile(r"^[A-Za-z0-9_-]+$")
# The recorded host numbers are fixed-precision strings. The idle verdict itself
# compares the raw sample, never these formatted strings.
PSI_RE = re.compile(r"^[0-9]+\.[0-9]{2}$")
THREE_DECIMAL_RE = re.compile(r"^[0-9]+\.[0-9]{3}$")
DECIMAL_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")
# The record-boundary path rule. The exact root token is the only absolute
# token that is always safe; ``/`` is never a prefix, so a startswith rule
# cannot exempt every absolute path.
SYSTEM_PATH_EXACT = ("/",)
SYSTEM_PATH_PREFIXES = (
    "/proc/",
    "/sys/",
    "/run/host/",
    "/etc/",
    "/.flatpak-info",
    "/dev/",
    "/usr/",
    "/lib/",
    "~/.claude/gsd-core/",
)
# A delimiter-aware tokenizer: whitespace, backticks, quotes, brackets,
# parentheses, ``@``, and the key/value separators ``=``, ``,``, ``;`` separate
# tokens. A path with a slash stays one token, so ``key=/abs/path`` is split
# into the key and the path before classification.
_PATH_TOKEN_SPLIT = re.compile(r"[\s`\"'\[\](){}@=,;]+")
_PATH_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")
_PATH_UNC_SHARE = re.compile(r"^\\\\[^\\\s]+\\[^\\\s]+")
_PATH_PRIVATE = re.compile(r"(?:^|[/\\])private[/\\]")
_PATH_TRAVERSAL = re.compile(r"(?:^|[/\\])\.\.(?:[/\\]|$)")
# A path-looking token, anchored on the separators a value can follow. The pipe
# separator is included so ``|/abs|`` cannot smuggle a path past the classifier;
# angle brackets are handled as delimiters in ``_classify_result_path`` because a
# ``<placeholder>/rel`` token is not a host path.
_PATH_ABS = re.compile(
    r"(?:^|[\s=:,;(\[{'\"|])(?:/|~(?=[/\\]|$)|\.[/\\]|[A-Za-z]:[\\/])")
# A recognized URI scheme. ``file://`` is not exempt (a local file URI carries
# a host path), but every other scheme is a reference, not a private path.
_PATH_URI = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
# Reference schemes that cite something external. Anything else (``file``,
# ``vscode``, ``cursor``, a bare drive letter) may carry a local path.
_REFERENCE_SCHEMES = frozenset((
    "http", "https", "git", "ssh", "sftp", "ftp", "ftps", "irc", "ircs",
    "news", "nntp", "svn", "hg", "bzr", "gemini", "gopher", "telnet",
))
# A raw frontend log line carries a clock time, either after a bracketed level
# or after the frontend name.
_TIMESTAMPED_LOG = (
    re.compile(r"\[[^\]]{1,40}\]\s+\d{1,2}:\d{2}:\d{2}"),
    re.compile(r"\b(?:RetroArch|retroarch)\b[^\n]{0,80}\b\d{1,2}:\d{2}:\d{2}\b"),
)
# RetroArch's command_get_status reply: "GET_STATUS PLAYING <system>,<base>,crc32=<hex>".
# The frontend prints crc32 with %lx, which is not zero-padded, so accept 1..8
# lowercase hex digits and compare the numeric value.
GET_STATUS_RE = re.compile(
    r"^GET_STATUS (PLAYING|PAUSED) ([^,\s]+),([^,]+),crc32=([0-9a-f]{1,8})$")
TELEMETRY_PREFIX = "Gamebloke telemetry"
TELEMETRY_ORDER = (
    "schema",
    "kind",
    "window_frames",
    "window_cycles",
    "session_frames",
    "window_wall_ns",
    "session_wall_ns",
    "run_mean_ns",
    "fps_milli",
    "input_timeline_sha256",
    "qualification",
    "build_id",
    "rom_sha256",
    "hle_mask",
    "run_nonce",
    "guest_cycles",
    "guest_instructions",
    "semantic_digest",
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
    "input_timeline_sha256",
    "qualification",
    "build_id",
    "rom_sha256",
    "hle_mask",
    "run_nonce",
    "guest_cycles",
    "guest_instructions",
    "semantic_digest",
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
    "window_cycles",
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
QUALIFICATION_VALUES = ("off", "canonical-v1")

# The repository root and the kit's own path. Computed at import without
# reading any file; the deck path never uses ROOT.
ROOT = Path(__file__).resolve().parents[1]
KIT_PATH = Path(__file__).resolve()

# A bounded amount of state shared with the signal handler.
_SUMMARY_EMITTED = False
_ACTIVE_PROCESS: Optional[subprocess.Popen] = None
# The frontend's process group id, captured at launch. It stays valid while any
# member of the group is alive, even after the leader exits and is reaped.
_ACTIVE_PGID: Optional[int] = None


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
    try:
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
            except OSError:
                pass
            raise
    except OSError as exc:
        refuse("output-unwritable",
               "%s: %s" % (path.name, exc.__class__.__name__))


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


# macOS maps /tmp, /var, and /etc to /private/...; that leading component is
# the system root, not an owner private directory. Strip it before scanning a
# resolved path so /tmp stays usable while a deeper "private" component is
# still refused.
_SYSTEM_PRIVATE_ROOTS = (Path("/private/tmp"), Path("/private/var"),
                         Path("/private/etc"))


def _resolved_parts(resolved: Path) -> Tuple[str, ...]:
    for root in _SYSTEM_PRIVATE_ROOTS:
        try:
            return resolved.relative_to(root).parts
        except ValueError:
            continue
    return resolved.parts


def check_private(path: Path, label: str) -> None:
    # Keep the lexical check on the argument as given.
    for part in Path(path).parts:
        if part == "private":
            refuse("private-path", "%s contains a private path component" % label)
    # Resolve symlinked parents so a link cannot smuggle the path into a
    # private target. The literal argument may be clean while its target is
    # not.
    try:
        resolved = Path(path).resolve()
    except OSError:
        resolved = Path(path).absolute()
    try:
        resolved.relative_to((ROOT / "private").resolve())
    except ValueError:
        pass
    else:
        refuse("private-path",
               "%s resolves under the project's private tree" % label)
    if "private" in _resolved_parts(resolved):
        refuse("private-path",
               "%s resolves through a private path component" % label)


def ensure_work_dir(work: Path) -> None:
    check_private(work, "work")
    if work.exists():
        lstat_directory(work, "work")
        # A reused work directory can carry a previous run's log or session
        # line, so it is refused rather than cleaned. Mirror
        # scripts/prepare-retroarch.py's task-root-not-empty refusal.
        try:
            if any(work.iterdir()):
                refuse("work-not-fresh",
                       "the work directory must be empty")
        except OSError as exc:
            refuse("work-unwritable", "work: %s" % exc.__class__.__name__)
    else:
        try:
            work.mkdir(parents=True)
        except OSError as exc:
            refuse("work-unwritable", "work: %s" % exc.__class__.__name__)


def write_run_nonce(work: Path) -> str:
    """Write a fresh per-run nonce under the work directory.

    A pre-existing nonce means this work directory already served a run, so it
    is refused rather than overwritten. The nonce binds the summary block to
    this directory and this launch.
    """
    path = work / "nonce"
    if path.exists() or path.is_symlink():
        refuse("nonce-reused", "the work directory already carries a nonce")
    nonce = secrets.token_hex(16)
    atomic_write_bytes(path, nonce.encode("ascii"))
    return nonce


def free_udp_port() -> int:
    """Return an ephemeral loopback UDP port the kernel just assigned."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def distinct_udp_ports() -> Tuple[int, int]:
    """Allocate two distinct ephemeral loopback UDP ports."""
    command_port = free_udp_port()
    remote_port = free_udp_port()
    while remote_port == command_port:
        remote_port = free_udp_port()
    return command_port, remote_port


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
    if mode == "deck":
        order = DECK_SUMMARY_FIELDS
    elif mode == "deck-observation":
        order = OBSERVATION_SUMMARY_FIELDS
    elif mode == "deck-control":
        order = CONTROL_SUMMARY_FIELDS
    elif mode == "rehearse":
        order = REHEARSAL_SUMMARY_FIELDS
    elif mode == "combine":
        order = COMBINED_SUMMARY_FIELDS
    elif mode == "headless":
        order = HEADLESS_SUMMARY_FIELDS
    else:
        order = SELF_CHECK_FIELDS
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

HEADLESS_SUMMARY_FIELDS = (
    "result",
    "runs",
    "guest_fps_min",
    "guest_fps_median",
    "guest_fps_max",
    "realtime_ratio_min",
    "realtime_ratio_median",
    "realtime_ratio_max",
    "meets_finish_line",
    "core_ratio_deck_min",
    "core_ratio_deck_median",
    "core_ratio_deck_max",
    "median_core_ratio_deck",
    "host_system",
    "host_machine",
    "host_cpu_model",
    "build_type",
    "compiler_id",
    "compiler_version",
    "fixture_id",
    "fixture_sha256",
    "profile",
    "profile_version",
    "schedule",
    "input_script_sha256",
    "time_bound_s",
)


def progress(step: int, total: int, name: str) -> None:
    print("progress: %d/%d %s" % (step, total, name), flush=True)


def print_refusal(exc: KitError) -> None:
    print("deck-qualification: refused %s: %s" %
          (exc.code, redact_refusal_detail(exc.detail)),
          file=sys.stderr, flush=True)


def convert_gate_error(exc: Exception) -> None:
    code = getattr(exc, "code", "internal-error")
    detail = getattr(exc, "detail", str(exc))
    refuse(code, detail)


# --- Lazy repository imports (self-check only) ------------------------------


def _add_repo_gates_path() -> None:
    # Isolated Python (-I) omits the script directory from sys.path.
    # A standalone Deck kit carries its measurement modules beside the script.
    gates = str(KIT_PATH.parent if (KIT_PATH.parent / "SHA256SUMS").is_file()
                else ROOT / "tests" / "gates")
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


def load_packaged_json(path: Path, label: str, limit: int) -> Any:
    """Read one packaged binding without a build tree or tracked profile."""
    info = lstat_regular(path, label)
    check_private(path, label)
    if info.st_size > limit:
        refuse("receipt-too-large",
               "the %s exceeds %d bytes" % (label, limit))
    return strict_json_bytes(read_bytes_bounded(path, limit, label), limit,
                             label)


def load_packaged_build_binding(path: Path) -> Dict[str, str]:
    data = load_packaged_json(path, "build-binding", HEADROOM_RECEIPT_LIMIT)
    check_keys(data, HEADROOM_BUILD_KEYS, "build-binding.")
    binding: Dict[str, str] = {}
    for key in sorted(HEADROOM_BUILD_KEYS):
        binding[key] = need(data, key, str, "build-binding.")
    return binding


def load_packaged_profile_binding(path: Path) -> Tuple[Dict[str, Any],
                                                       Dict[str, Any]]:
    data = load_packaged_json(path, "profile-binding",
                              HEADROOM_RECEIPT_LIMIT)
    if not isinstance(data, dict):
        refuse("profile-binding-malformed",
               "profile binding is not an object")
    fast_path = data.get("fast_path")
    if not isinstance(fast_path, dict):
        refuse("profile-binding-malformed",
               "profile binding has no fast_path object")
    binding = {key: value for key, value in data.items()
               if key != "fast_path"}
    check_keys(binding, HEADROOM_PROFILE_KEYS | {"contract_version"},
               "profile-binding.")
    for key in ("profile", "id", "bios_provider"):
        if not need(binding, key, str, "profile-binding."):
            refuse("profile-binding-malformed",
                   "profile-binding.%s is empty" % key)
    need(binding, "profile_version", int, "profile-binding.")
    if "contract_version" in binding:
        need(binding, "contract_version", int, "profile-binding.")
    check_keys(fast_path, HEADROOM_FAST_PATH_KEYS, "profile-binding.fast_path.")
    need(fast_path, "cpu_path", str, "profile-binding.fast_path.")
    services = need(fast_path, "hle_services", list,
                    "profile-binding.fast_path.")
    for service in services:
        if not isinstance(service, str) or not service:
            refuse("profile-binding-malformed",
                   "profile-binding.fast_path.hle_services has a non-string")
    return binding, fast_path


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


# --- Headless helpers (lazy repository imports) -----------------------------


def load_measure_module() -> Any:
    _add_repo_gates_path()
    try:
        import phase70_measure
    except Exception as exc:  # pragma: no cover - import failure is fatal
        refuse("gate-import-failed", "phase70_measure: %s" %
               exc.__class__.__name__)
    return phase70_measure


def headless_extract_sample(document: Dict[str, Any], label: str,
                            fixture_sha256: str) -> Dict[str, Any]:
    module = load_measure_module()
    try:
        return module.extract_sample(document, label, fixture_sha256)
    except Exception as exc:
        convert_gate_error(exc)


def observation_stats(cycles: int,
                      samples: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    module = load_measure_module()
    try:
        return module.observation_stats(cycles, samples)
    except Exception as exc:
        convert_gate_error(exc)


def headroom_stats(values: Sequence[float]) -> Dict[str, float]:
    module = load_measure_module()
    try:
        return module.stats(values)
    except Exception as exc:
        convert_gate_error(exc)


def check_claim_keys(receipt: Dict[str, Any]) -> None:
    module = load_measure_module()
    try:
        module.check_claims(receipt)
    except Exception as exc:
        convert_gate_error(exc)


def scan_receipt_paths(value: Any) -> None:
    module = load_measure_module()
    try:
        module.scan_receipt_paths(value)
    except Exception as exc:
        convert_gate_error(exc)


def _classify_result_token(token: str) -> bool:
    """True when a token is a path the record boundary must refuse."""
    for part in _PATH_TOKEN_SPLIT.split(token):
        if _classify_result_token_part(part):
            return True
    return False


def _is_reference_uri(token: str) -> bool:
    """True for a reference URL, never for a local path in disguise.

    Only a known reference scheme with a non-empty authority is exempt:
    ``https://host/...`` is a citation, while ``file://``, ``vscode://file/...``,
    a bare drive form, and an empty-authority ``https:///abs`` all carry a
    local path and must stay classifiable.
    """
    match = _PATH_URI.match(token)
    if match is None:
        return False
    if match.group(1).lower() not in _REFERENCE_SCHEMES:
        return False
    # An empty authority (``scheme:///abs``) means the "host" is empty and the
    # rest is an absolute local path.
    return not token[match.end():].startswith("/")


def _classify_result_token_part(token: str) -> bool:
    if not token or "$" in token:
        return False
    if _PATH_WINDOWS_DRIVE.match(token) or _PATH_UNC_SHARE.match(token):
        return True
    if _is_reference_uri(token):
        return False
    # A colon-separated value (``note:private/x``) must be classified after the
    # colon too. The drive check above ran on the unsplit token, so ``C:\...``
    # is still caught before this split. Splitting at the first colon keeps a
    # URI in the tail intact for the exemption above.
    if ":" in token:
        head, tail = token.split(":", 1)
        return (_classify_result_path(head) or _classify_result_path(tail))
    return _classify_result_path(token)


def _classify_result_path(token: str) -> bool:
    if not token or "$" in token:
        return False
    if _is_reference_uri(token):
        return False
    # A leading angle bracket or pipe is a Markdown/table/redirect delimiter,
    # and ``->`` is an arrow: classify the path after it. A
    # ``<placeholder>/rel`` token keeps its closing ``>``, which is not a path
    # start.
    candidate = token.lstrip("<>|")
    if "->" in candidate:
        candidate = candidate.rsplit("->", 1)[1]
    if _PATH_TRAVERSAL.search(candidate) or _PATH_PRIVATE.search(candidate):
        return True
    if _PATH_WINDOWS_DRIVE.match(candidate) or _PATH_UNC_SHARE.match(candidate):
        return True
    match = _PATH_ABS.search(candidate)
    if match is None:
        return False
    # ``_PATH_ABS`` may anchor on a leading separator such as ``:``; classify
    # the path itself, not the key that precedes it.
    start = match.start() + (1 if match.group(0)[0] in "=:,;([{'\"|" else 0)
    path = candidate[start:]
    if path in SYSTEM_PATH_EXACT:
        return False
    if path.startswith(SYSTEM_PATH_PREFIXES):
        return False
    if path.startswith("~"):
        return True
    if path.startswith("/"):
        components = [part for part in path.split("/") if part]
        if len(components) < 2:
            # A bare directory mention such as ``/Users/`` is not a file path.
            return False
        return True
    # A Windows drive or relative path reached through a separator.
    return True


def scan_result_paths(text: str) -> None:
    """Refuse a path-like token before a returned block reaches a record."""
    for line in text.splitlines():
        for token in _PATH_TOKEN_SPLIT.split(line):
            if _classify_result_token(token):
                refuse("result-path",
                       "the result block contains a path-like token: "
                       "<redacted-path>")


def _path_basename(token: str) -> str:
    trimmed = token.rstrip("/\\")
    for separator in ("/", "\\"):
        if separator in trimmed:
            trimmed = trimmed.rsplit(separator, 1)[-1]
    return trimmed or "redacted"


def redact_refusal_detail(detail: str) -> str:
    """Redact paths and raw log tails from a refusal detail before printing.

    A refusal built with an absolute log path or a raw log tail must never copy
    that content into public CI logs. Timestamped log lines are dropped, the
    ``stdout:`` and ``log ...:`` tail segments are replaced with a marker, and
    every remaining non-exempt path token is reduced to its basename.
    """
    kept = [line for line in detail.splitlines()
            if not any(pattern.search(line) for pattern in _TIMESTAMPED_LOG)]
    text = "\n".join(kept)
    text = re.sub(r"\bstdout:\s*.*", "stdout: redacted", text)
    text = re.sub(r"\blog [^:\n]*:\s*.*", "log: redacted", text)

    def replace(match: "re.Match[str]") -> str:
        token = match.group(0)
        return _path_basename(token) if _classify_result_token(token) else token

    # Split on the same key/value separators as the scanner so a
    # ``log_path=/abs/path`` detail is redacted to ``log_path=<basename>``.
    return re.sub(r"[^\s`\"'\[\](){}@=,;]+", replace, text)


def resolve_cli_path(value: str) -> Path:
    """Resolve a CLI path against the repository root when it is relative."""
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    return path


def headroom_events_text() -> str:
    return "\n".join(HEADROOM_EVENTS) + "\n"


def headroom_events_sha256() -> str:
    return hashlib.sha256(headroom_events_text().encode("utf-8")).hexdigest()


def headroom_event_digest() -> str:
    """The digest the runner reports over the parsed input events.

    This mirrors gbl_runner_input_timeline_digest (runner/run.c): the
    domain-separated prefix followed by a little-endian <QH> cycle/pressed-mask
    pair for each event. The runner's claim.input_timeline.sha256 is this
    value, not the SHA-256 of the input-script file text.
    """
    digest = hashlib.sha256()
    digest.update(HEADROOM_EVENTS_DOMAIN)
    for event in HEADROOM_EVENTS:
        cycle_text, mask_text = event.split()
        digest.update(struct.pack("<QH", int(cycle_text), int(mask_text)))
    return digest.hexdigest()


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def read_cpu_model() -> str:
    """Read only the CPU model; never the host name, user, or a home path."""
    system = platform.system()
    if system == "Darwin":
        try:
            completed = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True, text=True, timeout=10.0, check=False)
            if completed.returncode == 0 and completed.stdout.strip():
                return completed.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
        return "unknown"
    if system == "Linux":
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8",
                      errors="replace") as handle:
                for line in handle:
                    if line.startswith("model name"):
                        value = line.split(":", 1)[1].strip()
                        if value:
                            return value
        except OSError:
            pass
    return "unknown"


def headroom_host() -> Dict[str, str]:
    return {
        "system": platform.system() or "unknown",
        "release": platform.release() or "unknown",
        "machine": platform.machine() or "unknown",
        "cpu_model": read_cpu_model(),
    }


def check_reported_headless_binding(sample: Dict[str, Any],
                                    expected: Dict[str, Any],
                                    label: str) -> None:
    """Refuse a run whose observed profile binding is not the bound one."""
    if sample["reported_bios_provider"] != expected["bios_provider"]:
        refuse("profile-binding-mismatch",
               "%s: the runner reported a different bios_provider" % label)
    contract = expected.get("contract_version", expected["profile_version"])
    if sample["reported_contract_version"] != contract:
        refuse("profile-binding-mismatch",
               "%s: the runner reported a different contract version" % label)


def parse_raster_epoch(phase10: Dict[str, Any], label: str) -> Optional[int]:
    """Return phase10.raster.frame_epoch, which is present on every run.

    phase10.frame.epoch is null when the runner ends exactly on a frame
    boundary, so it cannot be the only observed-workload check.
    """
    raster = phase10.get("raster")
    if not isinstance(raster, dict):
        return None
    raw = raster.get("frame_epoch")
    if isinstance(raw, bool):
        refuse("headless-malformed",
               "%s: phase10.raster.frame_epoch is not an integer" % label)
    if isinstance(raw, int):
        return checked_epoch(raw, label)
    if isinstance(raw, str) and re.fullmatch(r"[0-9]{1,16}", raw) is not None:
        return checked_epoch(int(raw, 10), label)
    refuse("headless-malformed",
           "%s: phase10.raster.frame_epoch is not an integer" % label)


def checked_epoch(value: int, label: str) -> int:
    """Bound an observed frame epoch before any arithmetic or formatting."""
    if value < 0 or value > MAX_INTEGER:
        refuse("headless-malformed",
               "%s: phase10.raster.frame_epoch is out of range" % label)
    return value


def parse_uint_string(value: Any, label: str, name: str) -> int:
    """Parse one bounded integer string from a runner result document."""
    if not isinstance(value, str) or \
            re.fullmatch(r"(0x[0-9a-fA-F]{1,16}|[0-9]{1,16})",
                         value) is None:
        refuse("headless-malformed",
               "%s: %s is not an integer string" % (label, name))
    return int(value, 16) if value.startswith("0x") else int(value, 10)


def run_headless_replay(runner: Path, fixture: Path, frames: int,
                        script: Path, label: str, fixture_sha256: str,
                        time_bound: int, profile: Path,
                        expected_binding: Dict[str, Any],
                        measure_after_frames: int = 0) -> Dict[str, Any]:
    """Run one fresh-process bounded replay and return its measured sample."""
    global _ACTIVE_PROCESS
    argv = [str(runner), "--rom", str(fixture), "--frames", str(frames),
            "--input-script", str(script), "--profile", str(profile)]
    if measure_after_frames:
        argv.extend(["--measure-after-frames", str(measure_after_frames)])
    began = time.monotonic_ns()
    completed: Optional[subprocess.Popen] = None
    try:
        _ACTIVE_PROCESS = subprocess.Popen(
            argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        completed = _ACTIVE_PROCESS
        stdout, _stderr = _ACTIVE_PROCESS.communicate(timeout=time_bound)
    except subprocess.TimeoutExpired:
        if _ACTIVE_PROCESS is not None:
            _ACTIVE_PROCESS.kill()
        refuse("headless-timeout",
               "%s: the runner exceeded %ds" % (label, time_bound))
    except OSError as exc:
        refuse("headless-launch-failed",
               "%s: %s" % (label, exc.__class__.__name__))
    finally:
        _ACTIVE_PROCESS = None
    ended = time.monotonic_ns()
    if completed is None:
        refuse("headless-launch-failed", "%s: runner did not start" % label)
    if completed.returncode not in (0, 1):
        refuse("headless-exit", "%s: runner exit %d" %
               (label, completed.returncode))
    if ended <= began:
        refuse("headless-malformed",
               "%s: elapsed time is not positive" % label)
    try:
        document = strict_json_bytes(stdout, RESULT_LIMIT, label)
    except KitError:
        raise
    if not isinstance(document, dict):
        refuse("headless-malformed",
               "%s: output is not one JSON object" % label)
    phase10 = document.get("phase10")
    if not isinstance(phase10, dict):
        refuse("headless-malformed", "%s: phase10 is not an object" % label)
    frame = phase10.get("frame")
    if not isinstance(frame, dict):
        refuse("headless-malformed",
               "%s: phase10.frame is not an object" % label)
    raster_epoch = parse_raster_epoch(phase10, label)
    # A run that ends exactly on the frame budget reports a null capture-state
    # epoch. The raster epoch is always present, so use it for the observed
    # workload and fill the frame epoch the sample extractor reads.
    if frame.get("epoch") is None and raster_epoch is not None:
        frame["epoch"] = str(raster_epoch)
    sample = headless_extract_sample(document, label, fixture_sha256)
    check_reported_headless_binding(sample, expected_binding, label)
    time_block = document.get("time")
    if not isinstance(time_block, dict):
        refuse("headless-malformed", "%s: time is not an object" % label)
    budget_raw = time_block.get("budget_cycles")
    if not isinstance(budget_raw, str) or \
            re.fullmatch(r"(0x[0-9a-fA-F]{1,16}|[0-9]{1,16})",
                         budget_raw) is None:
        refuse("headless-malformed",
               "%s: time.budget_cycles is not an integer string" % label)
    budget_cycles = (int(budget_raw, 16) if budget_raw.startswith("0x")
                     else int(budget_raw, 10))
    if budget_cycles != frames * FRAME_CYCLES:
        refuse("frame-budget-mismatch",
               "%s: the runner's cycle budget is not %d frames" %
               (label, frames))
    observed_epoch = (raster_epoch if raster_epoch is not None
                      else sample["frame_epoch"])
    if observed_epoch != frames - 1:
        refuse("frame-epoch-mismatch",
               "%s: the runner's frame epoch is not consistent with %d frames" %
               (label, frames))
    frame_state = frame.get("state")
    if frame_state == "incomplete":
        if sample["cycles"] < budget_cycles:
            refuse("headless-refused",
                   "%s: the capture is incomplete before the frame budget" %
                   label)
    elif frame_state != "valid":
        refuse("headless-refused",
               "%s: phase10.frame.state is not valid" % label)
    claim = document.get("claim")
    timeline = claim.get("input_timeline") if isinstance(claim, dict) else None
    if not isinstance(timeline, dict) or timeline.get("kind") != "script":
        refuse("input-script-mismatch",
               "%s: the runner did not report the scripted input timeline" %
               label)
    if timeline.get("sha256") != headroom_event_digest():
        refuse("input-script-mismatch",
               "%s: the runner reports a different input-event digest" %
               label)
    elapsed_ns = ended - began
    cycles = sample["cycles"]
    run = {
        "cycles": cycles,
        "instructions": sample["instructions"],
        "frame_epoch": sample["frame_epoch"],
        "semantic_state": sample["semantic_state"],
        "termination": sample["termination"],
        "budget_cycles": budget_cycles,
        "reported_bios_provider": sample["reported_bios_provider"],
        "reported_contract_version": sample["reported_contract_version"],
    }
    if measure_after_frames:
        measured_cycles = parse_uint_string(
            time_block.get("measured_cycles"), label,
            "time.measured_cycles")
        measured_wall_ns = parse_uint_string(
            time_block.get("measured_wall_ns"), label,
            "time.measured_wall_ns")
        warmup_frames = parse_uint_string(
            time_block.get("warmup_frames"), label, "time.warmup_frames")
        if measured_wall_ns == 0:
            refuse("headless-malformed",
                   "%s: time.measured_wall_ns is zero" % label)
        if warmup_frames != measure_after_frames:
            refuse("frame-window-mismatch",
                   "%s: warmup_frames is not the requested discard" % label)
        run["measured_cycles"] = measured_cycles
        run["measured_wall_ns"] = measured_wall_ns
        run["warmup_frames"] = warmup_frames
        run["core_ratio_deck"] = "%.6f" % float(
            window_ratio(measured_cycles, measured_wall_ns))
    else:
        run["elapsed_ns"] = elapsed_ns
        run["guest_fps"] = cycles / FRAME_CYCLES / (elapsed_ns / 1e9)
        run["realtime_ratio"] = (
            cycles / REALTIME_CYCLES_PER_SECOND / (elapsed_ns / 1e9))
    return run


def headroom_statistics(
        runs: Sequence[Dict[str, Any]]) -> Tuple[Dict[str, Any],
                                                 Dict[str, Any]]:
    if not runs:
        refuse("observation-empty", "no runs to summarize")
    stats = {
        "guest_fps": headroom_stats([run["guest_fps"] for run in runs]),
        "realtime_ratio": headroom_stats(
            [run["realtime_ratio"] for run in runs]),
    }
    median = stats["realtime_ratio"]["median"]
    headroom = {
        "median_realtime_ratio": median,
        "finish_line_ratio": HEADROOM_FINISH_LINE_RATIO,
        "meets_finish_line": median >= HEADROOM_FINISH_LINE_RATIO,
    }
    return stats, headroom


def deck_statistics(
        runs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Summarize the runner-measured core_ratio_deck over the runs."""
    if not runs:
        refuse("observation-empty", "no runs to summarize")
    ratios = [float(window_ratio(run["measured_cycles"],
                                 run["measured_wall_ns"]))
              for run in runs]
    core = headroom_stats(ratios)
    return {
        "core_ratio_deck": core,
        "median_core_ratio_deck": "%.6f" % float(core["median"]),
    }


def build_headroom_receipt(runner_sha256: str, host: Dict[str, str],
                           build: Dict[str, str],
                           fixture: Dict[str, Any],
                           profile: Dict[str, Any],
                           fast_path: Dict[str, Any], script_sha: str,
                           runs: Sequence[Dict[str, Any]],
                           stats: Dict[str, Any],
                           headroom: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "schema": HEADROOM_SCHEMA,
        "status": "measured",
        "created_utc": now_utc(),
        "binding": {
            "host": host,
            "build": build,
            "fixture": fixture,
            "profile": profile,
            "fast_path": fast_path,
            "schedule": {
                "label": HEADROOM_SCHEDULE_LABEL,
                "events": list(HEADROOM_EVENTS),
                "digest": script_sha,
            },
            "input_script": {
                "sha256": script_sha,
                "lines": len(HEADROOM_EVENTS),
            },
            "load_condition": HEADLESS_LOAD_CONDITION,
            "runner_sha256": runner_sha256,
        },
        "runs": list(runs),
        "stats": stats,
        "headroom": headroom,
        "ceiling": dict(HEADROOM_CEILING),
        "not_measured": [dict(item) for item in HEADROOM_NOT_MEASURED],
        "error": None,
    }


def build_deck_headless_receipt(runner_sha256: str, host: Dict[str, str],
                                build: Dict[str, str],
                                fixture: Dict[str, Any],
                                profile: Dict[str, Any],
                                fast_path: Dict[str, Any], script_sha: str,
                                runs: Sequence[Dict[str, Any]],
                                stats: Dict[str, Any]) -> Dict[str, Any]:
    """Build the versioned Deck headless receipt with the measured span."""
    return {
        "schema": DECK_HEADLESS_SCHEMA,
        "status": "measured",
        "created_utc": now_utc(),
        "binding": {
            "host": host,
            "build": build,
            "fixture": fixture,
            "profile": profile,
            "fast_path": fast_path,
            "schedule": {
                "label": HEADROOM_SCHEDULE_LABEL,
                "events": list(HEADROOM_EVENTS),
                "digest": script_sha,
            },
            "input_script": {
                "sha256": script_sha,
                "lines": len(HEADROOM_EVENTS),
            },
            "load_condition": HEADLESS_LOAD_CONDITION,
            "runner_sha256": runner_sha256,
        },
        "runs": list(runs),
        "stats": stats,
        "ceiling": dict(HEADROOM_CEILING),
        "not_measured": [dict(item) for item in HEADROOM_NOT_MEASURED],
        "error": None,
    }


# --- Headroom receipt validation --------------------------------------------


def check_keys(node: Any, allowed: frozenset, where: str) -> None:
    if not isinstance(node, dict):
        refuse("receipt-malformed",
               "%s is not an object" % (where or "receipt"))
    for key in sorted(node):
        if key not in allowed:
            refuse("receipt-malformed", "unknown key %s%s" % (where, key))


def need(parent: Any, key: str, kind: Any, where: str) -> Any:
    name = where + key
    if not isinstance(parent, dict) or key not in parent:
        refuse("receipt-malformed", "missing key %s" % name)
    value = parent[key]
    if kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
        if isinstance(value, int) and abs(value) > MAX_INTEGER:
            refuse("receipt-malformed", "key %s is out of range" % name)
        if isinstance(value, float) and not math.isfinite(value):
            refuse("receipt-malformed", "key %s is not finite" % name)
    elif kind == "hex":
        if not is_hex64(value):
            refuse("receipt-malformed",
                   "key %s is not a lowercase SHA-256 digest" % name)
    elif kind == "str-or-null":
        if value is not None and not isinstance(value, str):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    elif kind is bool:
        if not isinstance(value, bool):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    elif kind is int:
        if isinstance(value, bool) or not isinstance(value, int):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
        if abs(value) > MAX_INTEGER:
            refuse("receipt-malformed", "key %s is out of range" % name)
    elif not isinstance(value, kind):
        refuse("receipt-malformed", "key %s has the wrong type" % name)
    return value


def check_stat_object(value: Any, where: str) -> None:
    check_keys(value, HEADROOM_STAT_KEYS, where)
    for key in sorted(HEADROOM_STAT_KEYS):
        number = need(value, key, "number", where)
        if not math.isfinite(float(number)) or number < 0:
            refuse("receipt-malformed",
                   "%s%s is not a finite nonnegative number" % (where, key))


def validate_headroom_receipt(receipt: Any) -> Dict[str, Any]:
    """Check one headless receipt; raise KitError on any refusal."""
    if not isinstance(receipt, dict):
        refuse("receipt-malformed", "receipt is not an object")
    schema = receipt.get("schema")
    if schema not in (HEADROOM_SCHEMA, DECK_HEADLESS_SCHEMA):
        refuse("receipt-schema-mismatch",
               "schema is not %s or %s" %
               (HEADROOM_SCHEMA, DECK_HEADLESS_SCHEMA))
    deck = schema == DECK_HEADLESS_SCHEMA
    scan_receipt_paths(receipt)
    check_claim_keys(receipt)
    check_keys(receipt,
               DECK_HEADLESS_TOP_KEYS if deck else HEADROOM_TOP_KEYS, "")
    if need(receipt, "status", str, "") != "measured":
        refuse("receipt-not-measured", "status is not measured")
    created = need(receipt, "created_utc", str, "")
    if CREATED_UTC_RE.match(created) is None:
        refuse("receipt-malformed", "created_utc is not a UTC timestamp")

    binding = need(receipt, "binding", dict, "")
    check_keys(binding, HEADROOM_BINDING_KEYS, "binding.")
    host = need(binding, "host", dict, "binding.")
    check_keys(host, HEADROOM_HOST_KEYS, "binding.host.")
    for key in sorted(HEADROOM_HOST_KEYS):
        if not need(host, key, str, "binding.host."):
            refuse("receipt-malformed", "binding.host.%s is empty" % key)
    build = need(binding, "build", dict, "binding.")
    check_keys(build, HEADROOM_BUILD_KEYS, "binding.build.")
    for key in sorted(HEADROOM_BUILD_KEYS):
        need(build, key, str, "binding.build.")
    need(binding, "runner_sha256", "hex", "binding.")
    condition = need(binding, "load_condition", str, "binding.")
    if not condition:
        refuse("receipt-malformed", "binding.load_condition is empty")

    fixture = need(binding, "fixture", dict, "binding.")
    check_keys(fixture, HEADROOM_FIXTURE_KEYS, "binding.fixture.")
    if need(fixture, "id", str, "binding.fixture.") != PINNED_FIXTURE_ID:
        refuse("fixture-binding-invalid", "fixture id is not the pinned id")
    if need(fixture, "sha256", "hex", "binding.fixture.") != \
            PINNED_FIXTURE_SHA256:
        refuse("fixture-digest-mismatch",
               "fixture SHA-256 differs from the pinned digest")
    if need(fixture, "bytes", int, "binding.fixture.") <= 0:
        refuse("fixture-binding-invalid", "fixture bytes is not positive")
    frames = need(fixture, "frames", int, "binding.fixture.")
    expected_frames = HEADLESS_DECK_FRAMES if deck else HEADLESS_DEFAULT_FRAMES
    if frames != expected_frames:
        refuse("fixture-binding-invalid",
               "fixture frames is not %d" % expected_frames)
    if need(fixture, "budget_cycles", int, "binding.fixture.") != \
            frames * FRAME_CYCLES:
        refuse("fixture-binding-invalid",
               "fixture budget_cycles is not frames * %d" % FRAME_CYCLES)

    profile = need(binding, "profile", dict, "binding.")
    check_keys(profile, HEADROOM_PROFILE_KEYS | {"contract_version"},
               "binding.profile.")
    profile_path = need(profile, "profile", str, "binding.profile.")
    if not profile_path:
        refuse("receipt-malformed", "binding.profile.profile is empty")
    if Path(profile_path).is_absolute():
        refuse("receipt-malformed",
               "binding.profile.profile is not repository-relative")
    if deck and profile_path == PACKAGE_PROFILE_NAME:
        # Keep the receipt portable while validating the actual kit copy.
        # A repository checkout has no packaged copy beside the script.
        packaged = KIT_PATH.parent / PACKAGE_PROFILE_NAME
        if not (KIT_PATH.parent / "SHA256SUMS").is_file():
            packaged = ROOT / "profiles" / PACKAGE_PROFILE_NAME
        expected_binding, expected_fast = load_expected_bindings(str(packaged))
        expected_binding["profile"] = PACKAGE_PROFILE_NAME
    else:
        expected_binding, expected_fast = load_expected_bindings(profile_path)
    if profile != expected_binding:
        refuse("profile-binding-mismatch",
               "binding.profile differs from the tracked profile")
    fast_path = need(binding, "fast_path", dict, "binding.")
    check_keys(fast_path, HEADROOM_FAST_PATH_KEYS, "binding.fast_path.")
    if fast_path != expected_fast:
        refuse("profile-binding-mismatch",
               "binding.fast_path differs from the tracked profile")

    schedule = need(binding, "schedule", dict, "binding.")
    check_keys(schedule, HEADROOM_SCHEDULE_KEYS, "binding.schedule.")
    if need(schedule, "label", str, "binding.schedule.") != \
            HEADROOM_SCHEDULE_LABEL:
        refuse("schedule-mismatch", "binding.schedule.label is not canonical")
    events = need(schedule, "events", list, "binding.schedule.")
    if events != list(HEADROOM_EVENTS):
        refuse("schedule-mismatch",
               "binding.schedule.events is not the canonical list")
    if need(schedule, "digest", "hex", "binding.schedule.") != \
            headroom_events_sha256():
        refuse("schedule-mismatch",
               "binding.schedule.digest does not match the canonical events")

    script = need(binding, "input_script", dict, "binding.")
    check_keys(script, HEADROOM_INPUT_SCRIPT_KEYS, "binding.input_script.")
    if need(script, "sha256", "hex", "binding.input_script.") != \
            headroom_events_sha256():
        refuse("input-script-mismatch",
               "binding.input_script.sha256 does not match the canonical "
               "script")
    if need(script, "lines", int, "binding.input_script.") != \
            len(HEADROOM_EVENTS):
        refuse("input-script-mismatch",
               "binding.input_script.lines does not match the canonical "
               "script")

    runs = need(receipt, "runs", list, "")
    if not HEADLESS_MIN_RUNS <= len(runs) <= HEADLESS_MAX_RUNS:
        refuse("run-count-invalid",
               "runs is outside %d..%d" %
               (HEADLESS_MIN_RUNS, HEADLESS_MAX_RUNS))
    guest_work = []
    for index, run in enumerate(runs):
        where = "runs[%d]." % index
        check_keys(run, DECK_RUN_KEYS if deck else HEADROOM_RUN_KEYS, where)
        cycles = need(run, "cycles", int, where)
        instructions = need(run, "instructions", int, where)
        frame_epoch = need(run, "frame_epoch", int, where)
        if cycles < 0 or instructions < 0 or frame_epoch < 0:
            refuse("run-malformed", "%sguest-work counters are negative" % where)
        budget_cycles = need(run, "budget_cycles", int, where)
        if budget_cycles != frames * FRAME_CYCLES:
            refuse("frame-budget-mismatch",
                   "%sbudget_cycles is not frames * %d" %
                   (where, FRAME_CYCLES))
        if frame_epoch != frames - 1:
            refuse("frame-epoch-mismatch",
                   "%sframe_epoch is not consistent with the frame budget" %
                   where)
        semantic = need(run, "semantic_state", str, where)
        if not semantic:
            refuse("run-malformed", "%ssemantic_state is empty" % where)
        termination = need(run, "termination", str, where)
        if termination != "timeout":
            refuse("run-malformed", "%stermination is not timeout" % where)
        reported_provider = need(run, "reported_bios_provider", str, where)
        reported_contract = need(run, "reported_contract_version", int, where)
        check_reported_headless_binding(
            {"reported_bios_provider": reported_provider,
             "reported_contract_version": reported_contract},
            expected_binding, where)
        if deck:
            measured_cycles = need(run, "measured_cycles", int, where)
            measured_wall_ns = need(run, "measured_wall_ns", int, where)
            warmup = need(run, "warmup_frames", int, where)
            if measured_cycles <= 0 or measured_wall_ns <= 0:
                refuse("run-malformed",
                       "%sthe measured span is not positive" % where)
            if warmup != HEADLESS_MEASURED_DISCARD_FRAMES:
                refuse("frame-window-mismatch",
                       "%swarmup_frames is not the requested discard" % where)
            core_text = need(run, "core_ratio_deck", str, where)
            expected_core = "%.6f" % float(
                window_ratio(measured_cycles, measured_wall_ns))
            if core_text != expected_core:
                refuse("sample-mismatch",
                       "%score_ratio_deck does not match the measured "
                       "integers" % where)
        else:
            elapsed = need(run, "elapsed_ns", int, where)
            if elapsed <= 0:
                refuse("run-malformed",
                       "%selapsed_ns is not positive" % where)
            guest_fps = need(run, "guest_fps", "number", where)
            ratio = need(run, "realtime_ratio", "number", where)
            expected_fps = cycles / FRAME_CYCLES / (elapsed / 1e9)
            expected_ratio = cycles / REALTIME_CYCLES_PER_SECOND / \
                (elapsed / 1e9)
            if guest_fps != expected_fps or ratio != expected_ratio:
                refuse("sample-mismatch",
                       "%sguest_fps or realtime_ratio does not match cycles "
                       "and elapsed_ns" % where)
        guest_work.append(
            (cycles, instructions, frame_epoch, semantic, termination))
    if len(set(guest_work)) != 1:
        refuse("run-disagreement",
               "runs do not agree on the guest-work counters")

    stats = need(receipt, "stats", dict, "")
    if deck:
        check_keys(stats, DECK_STATS_TOP_KEYS, "stats.")
        expected_stats = deck_statistics(runs)
        core_stats = need(stats, "core_ratio_deck", dict, "stats.")
        check_keys(core_stats, DECK_STATS_KEYS, "stats.core_ratio_deck.")
        for key in sorted(DECK_STATS_KEYS):
            number = need(core_stats, key, "number", "stats.core_ratio_deck.")
            if not math.isfinite(float(number)) or number < 0:
                refuse("receipt-malformed",
                       "stats.core_ratio_deck.%s is not a finite nonnegative "
                       "number" % key)
        if core_stats != expected_stats["core_ratio_deck"]:
            refuse("stat-mismatch",
                   "stats.core_ratio_deck does not match the run ratios")
        median_text = need(stats, "median_core_ratio_deck", str, "stats.")
        if median_text != expected_stats["median_core_ratio_deck"]:
            refuse("stat-mismatch",
                   "stats.median_core_ratio_deck does not recompute from the "
                   "run ratios")
    else:
        check_keys(stats, HEADROOM_STATS_KEYS, "stats.")
        expected_stats = {
            "guest_fps": headroom_stats([run["guest_fps"] for run in runs]),
            "realtime_ratio": headroom_stats(
                [run["realtime_ratio"] for run in runs]),
        }
        for name in sorted(HEADROOM_STATS_KEYS):
            check_stat_object(stats[name], "stats.%s." % name)
            if stats[name] != expected_stats[name]:
                refuse("stat-mismatch",
                       "stats.%s does not match the samples" % name)

        headroom = need(receipt, "headroom", dict, "")
        check_keys(headroom, HEADROOM_HEADROOM_KEYS, "headroom.")
        median = need(headroom, "median_realtime_ratio", "number", "headroom.")
        finish = need(headroom, "finish_line_ratio", "number", "headroom.")
        meets = need(headroom, "meets_finish_line", bool, "headroom.")
        if median != expected_stats["realtime_ratio"]["median"]:
            refuse("headroom-mismatch",
                   "headroom.median_realtime_ratio is not the median sample "
                   "ratio")
        if finish != HEADROOM_FINISH_LINE_RATIO:
            refuse("headroom-mismatch",
                   "headroom.finish_line_ratio is not %s" %
                   HEADROOM_FINISH_LINE_RATIO)
        if meets != (median >= HEADROOM_FINISH_LINE_RATIO):
            refuse("headroom-mismatch",
                   "headroom.meets_finish_line is inconsistent with the "
                   "median ratio")

    ceiling = need(receipt, "ceiling", dict, "")
    check_keys(ceiling, HEADROOM_CEILING_KEYS, "ceiling.")
    if ceiling != HEADROOM_CEILING:
        refuse("receipt-ceiling-violated",
               "ceiling differs from the pinned ceiling")

    not_measured = need(receipt, "not_measured", list, "")
    if not_measured != [dict(item) for item in HEADROOM_NOT_MEASURED]:
        refuse("receipt-not-measured-mismatch",
               "not_measured does not match the recorded limits")
    for index, item in enumerate(not_measured):
        check_keys(item, HEADROOM_NOT_MEASURED_KEYS,
                   "not_measured[%d]." % index)

    if need(receipt, "error", "str-or-null", "") is not None:
        refuse("receipt-malformed", "error is not null")
    return receipt


# --- Self-check -------------------------------------------------------------


def run_expected_output(runner: Path, fixture: Path, work: Path,
                        fixture_sha256: str,
                        timeout: float) -> Dict[str, Any]:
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
        stdout, _stderr = _ACTIVE_PROCESS.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if _ACTIVE_PROCESS is not None:
            _ACTIVE_PROCESS.kill()
        refuse("expected-output-timeout",
               "the runner exceeded %.0fs" % timeout)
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
    deadline = time.monotonic() + max(1, args.time_bound)

    def write_partial(step: str) -> None:
        state["step"] = step
        try:
            atomic_write_json(partial_path, state)
        except KitError:
            refuse("work-unwritable", "the work directory is not writable")

    def handler(signum: int, _frame: Any) -> None:
        state["result"] = "incomplete"
        state["reason"] = "interrupted"
        try:
            atomic_write_json(partial_path, state)
        except KitError:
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
        profile = resolve_cli_path(args.profile)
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
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            refuse("time-bound-exceeded",
                   "the self-check reached its %ds bound before the runner" %
                   args.time_bound)
        sample = run_expected_output(runner, fixture, work, fixture_sha256,
                                     remaining)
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
        except KitError:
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


# --- Headless headroom ------------------------------------------------------


def headless_command(args: argparse.Namespace) -> int:
    global _ACTIVE_PROCESS
    work = resolve_cli_path(args.work)
    output = resolve_cli_path(args.output)
    ensure_work_dir(work)
    check_private(output, "output")
    state: Dict[str, Any] = {
        "schema": "gamebloke.phase72-headless/1",
        "mode": "headless",
        "result": "incomplete",
        "step": "start",
        "time_bound_s": args.time_bound,
    }
    partial_path = work / "headless.json"
    total = 8

    def write_partial(step: str) -> None:
        state["step"] = step
        try:
            atomic_write_json(partial_path, state)
        except KitError:
            refuse("work-unwritable", "the work directory is not writable")

    def handler(signum: int, _frame: Any) -> None:
        state["result"] = "incomplete"
        state["reason"] = "interrupted"
        try:
            atomic_write_json(partial_path, state)
        except KitError:
            pass
        if _ACTIVE_PROCESS is not None:
            try:
                _ACTIVE_PROCESS.kill()
            except OSError:
                pass
        emit_summary("headless", state)
        raise SystemExit(128 + signum)

    previous = {}
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            previous[signum] = signal.signal(signum, handler)
        except (ValueError, OSError):
            pass
    try:
        if args.runs < HEADLESS_MIN_RUNS or args.runs > HEADLESS_MAX_RUNS:
            refuse("runs-invalid", "runs is outside %d..%d" %
                   (HEADLESS_MIN_RUNS, HEADLESS_MAX_RUNS))
        if args.frames < 1:
            refuse("frames-invalid", "frames must be positive")
        # The Mac headroom receipt keeps the 600-frame no-discard window; the
        # Deck receipt is the 960-frame budget with the first 60 discarded, a
        # 900-frame measured span. Any other pair is refused.
        if args.frames == HEADLESS_DEFAULT_FRAMES and \
                args.measure_after_frames == 0:
            deck = False
        elif args.frames == HEADLESS_DECK_FRAMES and \
                args.measure_after_frames == HEADLESS_MEASURED_DISCARD_FRAMES:
            deck = True
        else:
            refuse("frames-invalid",
                   "frames/discard must be %d/0 or %d/%d" %
                   (HEADLESS_DEFAULT_FRAMES, HEADLESS_DECK_FRAMES,
                    HEADLESS_MEASURED_DISCARD_FRAMES))
        if args.build_dir is not None and args.build_binding is not None:
            refuse("binding-conflict",
                   "both --build-dir and --build-binding were supplied")
        if args.build_dir is None and args.build_binding is None:
            refuse("build-binding-missing",
                   "no --build-dir or --build-binding was supplied")
        if args.profile is not None and args.profile_binding is not None:
            refuse("binding-conflict",
                   "both --profile and --profile-binding were supplied")
        if args.profile is None and args.profile_binding is None:
            refuse("profile-binding-missing",
                   "no --profile or --profile-binding was supplied")
        if args.time_bound < 1:
            refuse("time-bound-invalid", "the time bound must be positive")

        progress(1, total, "validate runner")
        runner = resolve_cli_path(args.runner)
        lstat_regular(runner, "runner")
        check_private(runner, "runner")
        runner_sha256 = sha256_file(runner)
        state["runner_sha256"] = runner_sha256
        write_partial("validate-runner")

        progress(2, total, "validate fixture")
        fixture = resolve_cli_path(args.fixture)
        lstat_regular(fixture, "fixture")
        check_private(fixture, "fixture")
        fixture_sha256 = sha256_file(fixture)
        if fixture_sha256 != PINNED_FIXTURE_SHA256:
            refuse("fixture-digest-mismatch",
                   "fixture SHA-256 differs from the pinned digest")
        fixture_bytes = fixture.stat().st_size
        state["fixture_id"] = PINNED_FIXTURE_ID
        state["fixture_sha256"] = fixture_sha256
        write_partial("validate-fixture")

        progress(3, total, "load profile")
        if args.profile_binding is not None:
            binding, fast_path = load_packaged_profile_binding(
                resolve_cli_path(args.profile_binding))
            profile = Path(binding["profile"])
            if profile == Path(PACKAGE_PROFILE_NAME):
                profile = KIT_PATH.parent / PACKAGE_PROFILE_NAME
        else:
            profile = resolve_cli_path(args.profile)
            lstat_regular(profile, "profile")
            check_private(profile, "profile")
            binding, fast_path = load_expected_bindings(str(profile))
            try:
                relative_profile = profile.resolve().relative_to(
                    ROOT.resolve())
            except ValueError:
                refuse("profile-not-tracked",
                       "the profile is outside the tracked repository")
            binding["profile"] = relative_profile.as_posix()
        state["profile"] = binding["profile"]
        state["profile_version"] = binding["profile_version"]
        write_partial("load-profile")

        progress(4, total, "read build")
        if args.build_binding is not None:
            build = load_packaged_build_binding(
                resolve_cli_path(args.build_binding))
        else:
            build_dir = resolve_cli_path(args.build_dir)
            lstat_directory(build_dir, "build")
            build = load_build_binding(build_dir)
        state["build_type"] = build["type"]
        state["compiler_id"] = build["compiler_id"]
        state["compiler_version"] = build["compiler_version"]
        write_partial("read-build")

        progress(5, total, "write input script")
        script_path = work / "input-script.txt"
        script_bytes = headroom_events_text().encode("utf-8")
        atomic_write_bytes(script_path, script_bytes)
        script_sha = hashlib.sha256(script_bytes).hexdigest()
        if script_sha != headroom_events_sha256():
            refuse("input-script-mismatch",
                   "the generated input script digest drifted")
        state["schedule"] = HEADROOM_SCHEDULE_LABEL
        state["input_script_sha256"] = script_sha
        write_partial("write-input-script")

        progress(6, total, "run headless replay")
        runs = []
        for index in range(args.runs):
            runs.append(run_headless_replay(
                runner, fixture, args.frames, script_path,
                "run-%d" % (index + 1), fixture_sha256, args.time_bound,
                profile, binding, args.measure_after_frames))
        if deck:
            stats = deck_statistics(runs)
            state["runs"] = len(runs)
            state["core_ratio_deck_min"] = "%.6f" % \
                stats["core_ratio_deck"]["min"]
            state["core_ratio_deck_median"] = "%.6f" % \
                stats["core_ratio_deck"]["median"]
            state["core_ratio_deck_max"] = "%.6f" % \
                stats["core_ratio_deck"]["max"]
            state["median_core_ratio_deck"] = \
                stats["median_core_ratio_deck"]
        else:
            stats, headroom = headroom_statistics(runs)
            state["runs"] = len(runs)
            state["guest_fps_min"] = "%.3f" % stats["guest_fps"]["min"]
            state["guest_fps_median"] = "%.3f" % stats["guest_fps"]["median"]
            state["guest_fps_max"] = "%.3f" % stats["guest_fps"]["max"]
            state["realtime_ratio_min"] = "%.3f" % \
                stats["realtime_ratio"]["min"]
            state["realtime_ratio_median"] = "%.3f" % \
                stats["realtime_ratio"]["median"]
            state["realtime_ratio_max"] = "%.3f" % \
                stats["realtime_ratio"]["max"]
            state["meets_finish_line"] = headroom["meets_finish_line"]
        write_partial("run-headless-replay")

        host = headroom_host()
        state["host_system"] = host["system"]
        state["host_machine"] = host["machine"]
        state["host_cpu_model"] = host["cpu_model"]

        fixture_binding = {
            "id": PINNED_FIXTURE_ID,
            "sha256": fixture_sha256,
            "bytes": fixture_bytes,
            "frames": args.frames,
            "budget_cycles": args.frames * FRAME_CYCLES,
        }
        if deck:
            receipt = build_deck_headless_receipt(
                runner_sha256, host, build, fixture_binding, binding,
                fast_path, script_sha, runs, stats)
        else:
            receipt = build_headroom_receipt(
                runner_sha256, host, build, fixture_binding, binding,
                fast_path, script_sha, runs, stats, headroom)

        progress(7, total, "validate receipt")
        validate_headroom_receipt(receipt)
        write_partial("validate-receipt")

        progress(8, total, "write receipt")
        if not output.parent.is_dir():
            refuse("output-unwritable", "the output directory is missing")
        try:
            atomic_write_json(output, receipt)
        except OSError as exc:
            refuse("output-unwritable", exc.__class__.__name__)
        state["result"] = "pass"
        state["step"] = "write-receipt"
        atomic_write_json(partial_path, state)
        emit_summary("headless", state)
        return 0
    except KitError as exc:
        state["result"] = "refused"
        state["reason"] = exc.code
        try:
            atomic_write_json(partial_path, state)
        except KitError:
            pass
        print_refusal(exc)
        emit_summary("headless", state)
        return 2
    finally:
        for signum, prior in previous.items():
            try:
                signal.signal(signum, prior)
            except (ValueError, OSError):
                pass


def validate_headroom_command(args: argparse.Namespace) -> int:
    receipt_path = resolve_cli_path(args.receipt)
    check_private(receipt_path, "receipt")
    lstat_regular(receipt_path, "receipt")
    if receipt_path.stat().st_size > HEADROOM_RECEIPT_LIMIT:
        refuse("receipt-too-large",
               "the receipt exceeds %d bytes" % HEADROOM_RECEIPT_LIMIT)
    with open(receipt_path, "rb") as handle:
        raw = handle.read()
    receipt = strict_json_bytes(raw, HEADROOM_RECEIPT_LIMIT, "receipt")
    validate_headroom_receipt(receipt)
    if receipt["schema"] == DECK_HEADLESS_SCHEMA:
        print("deck-headless: valid runs=%d median_core_ratio_deck=%s" %
              (len(receipt["runs"]),
               receipt["stats"]["median_core_ratio_deck"]))
        return 0
    ratio = receipt["stats"]["realtime_ratio"]["median"]
    meets = receipt["headroom"]["meets_finish_line"]
    print("headroom: valid runs=%d realtime_ratio_median=%.3f "
          "meets_finish_line=%s" %
          (len(receipt["runs"]), ratio, "true" if meets else "false"))
    return 0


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
    # linux-lane.sh requires an absolute output directory, and the plan's
    # command passes a repository-relative one. The private-path guard runs on
    # the argument as given: on macOS /tmp resolves to /private/tmp, which is
    # not the owner's private tree.
    out_arg = Path(args.out)
    check_private(out_arg, "out")
    out = out_arg.resolve()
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
    # The lane refuses an output directory inside the repository, so build in
    # a task-owned temporary directory and copy the module into the caller's
    # requested output afterwards.
    staging = Path(tempfile.mkdtemp(prefix="gamebloke-phase72-core-"))
    try:
        try:
            completed = subprocess.run(
                ["sh", str(lane), "retain-module", str(staging), "gcc"],
                capture_output=True, text=True, timeout=3600.0, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            refuse("build-core-failed", "%s" % exc.__class__.__name__)
        if completed.returncode != 0:
            tail = (completed.stderr or completed.stdout or "").strip() \
                .splitlines()
            for line in tail[-10:]:
                print(line, file=sys.stderr, flush=True)
            refuse("build-core-failed", tail[-1] if tail else "lane failed")
        staged_module = staging / "gamebloke_libretro.so"
        lstat_regular(staged_module, "module")
        try:
            shutil.copyfile(staged_module, out / "gamebloke_libretro.so")
        except OSError as exc:
            refuse("output-unwritable", exc.__class__.__name__)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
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

# The Phase 72 transfer shape: the kit, the manifest, the core, the fixture, and
# the two renamed fixture notices.
PACKAGE_BASE_NAMES = (
    "deck-qualification.py",
    "workload-manifest.txt",
    "gamebloke_libretro.so",
    "rkanoid-fast-smoke.gba",
    "rkanoid-fast-smoke-NOTICE.md",
    "rkanoid-fast-smoke-LICENSE.txt",
)
# The Phase 75 Deck shape adds the static headless runner, the packaged profile
# copy, the container-written build binding, and the generated profile binding.
PACKAGE_MEASURE_MODULES = (
    "phase35_benchmark.py",
    "phase60_measure.py",
    "phase70_measure.py",
)
PACKAGE_DECK_NAMES = (
    "gamebloke-run",
    "agb-hle.json",
    "build-binding.json",
    "profile-binding.json",
) + PACKAGE_MEASURE_MODULES
PACKAGE_PROFILE_NAME = "agb-hle.json"
PACKAGE_ALLOWED_NAMES = frozenset(
    PACKAGE_BASE_NAMES + PACKAGE_DECK_NAMES + ("SHA256SUMS",))


def package_input(path: Path, label: str) -> os.stat_result:
    """Require one named package input, refusing an absent or linked file."""
    try:
        info = path.lstat()
    except OSError:
        refuse("package-missing-input", "the %s input is missing" % label)
    if stat.S_ISLNK(info.st_mode):
        refuse("package-input-symlink", "%s must not be a symlink" % label)
    if not stat.S_ISREG(info.st_mode):
        refuse("package-input-not-regular", "%s must be a regular file" % label)
    check_private(path, label)
    return info


def _binding_value_leaks(value: str) -> bool:
    """True when a binding string carries an absolute or private path token."""
    if _classify_result_token(value):
        return True
    for part in _PATH_TOKEN_SPLIT.split(value):
        # A GCC-style single-letter flag prefix (``-I``, ``-L``) is not part
        # of the path.
        candidate = re.sub(r"^-[A-Za-z]", "", part)
        if _PATH_PRIVATE.search(candidate) or _PATH_TRAVERSAL.search(candidate):
            return True
    return False


def check_binding_paths(value: Any, label: str) -> None:
    """Refuse a host path anywhere in a packaged binding.

    A repo-relative profile label such as ``profiles/agb-hle.json`` is allowed;
    an absolute, home, Windows-drive, private, or parent path is not.
    """
    if isinstance(value, dict):
        for key, item in value.items():
            check_binding_paths(key, label)
            check_binding_paths(item, label)
    elif isinstance(value, list):
        for item in value:
            check_binding_paths(item, label)
    elif isinstance(value, str):
        if _binding_value_leaks(value):
            refuse("binding-path-leak",
                   "the %s contains a host path" % label)


def check_package_output(out: Path, expected: Sequence[str]) -> None:
    """Refuse any file in the assembled package outside the allowlist."""
    try:
        present = {entry.name for entry in out.iterdir()}
    except OSError as exc:
        refuse("package-unreadable", exc.__class__.__name__)
    if present - set(expected):
        refuse("package-extra-file",
               "the package contains a file outside the allowlist")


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
    manifest = manifest_path() if args.manifest is None else \
        resolve_cli_path(args.manifest)
    package_input(manifest, "manifest")
    runner = None
    if args.runner is not None:
        runner = resolve_cli_path(args.runner)
        package_input(runner, "runner")
    profile_copy = None
    profile_binding = None
    if args.profile is not None:
        profile_copy = resolve_cli_path(args.profile)
        package_input(profile_copy, "profile")
        binding, fast_path = load_expected_bindings(args.profile)
        # The packaged copy is named beside the kit, so the binding names the
        # copy rather than the tracked repo-relative path.
        binding["profile"] = PACKAGE_PROFILE_NAME
        profile_binding = dict(binding)
        profile_binding["fast_path"] = fast_path
        check_binding_paths(profile_binding, "profile-binding")
    build_binding = None
    if args.build_binding is not None:
        build_binding = resolve_cli_path(args.build_binding)
        package_input(build_binding, "build-binding")
        # The binding is copied byte-for-byte after its keys and path tokens
        # are validated.
        check_binding_paths(
            load_packaged_build_binding(build_binding), "build-binding")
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
    sources: List[Tuple[Path, str]] = [
        (KIT_PATH, "deck-qualification.py"),
        (manifest, "workload-manifest.txt"),
        (core, "gamebloke_libretro.so"),
        (fixture, "rkanoid-fast-smoke.gba"),
        (ROOT / "tests" / "fixtures" / "rkanoid-homebrew-NOTICE.md",
         "rkanoid-fast-smoke-NOTICE.md"),
        (ROOT / "tests" / "fixtures" / "rkanoid-MIT-LICENSE.txt",
         "rkanoid-fast-smoke-LICENSE.txt"),
    ]
    if runner is not None:
        sources.append((runner, "gamebloke-run"))
        for name in PACKAGE_MEASURE_MODULES:
            sources.append((ROOT / "tests" / "gates" / name, name))
    if profile_copy is not None:
        sources.append((profile_copy, PACKAGE_PROFILE_NAME))
    if build_binding is not None:
        sources.append((build_binding, "build-binding.json"))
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
    expected_names = [name for _source, name in sources]
    if profile_binding is not None:
        try:
            atomic_write_json(out / "profile-binding.json", profile_binding)
        except KitError:
            raise
        except OSError as exc:
            refuse("output-unwritable",
                   "profile-binding.json: %s" % exc.__class__.__name__)
        entries.append("%s  %s" % (sha256_file(out / "profile-binding.json"),
                                   "profile-binding.json"))
        expected_names.append("profile-binding.json")
    atomic_write_bytes(out / "SHA256SUMS",
                       ("\n".join(entries) + "\n").encode("utf-8"))
    expected_names.append("SHA256SUMS")
    check_package_output(out, expected_names)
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


def _parse_sha256_or_null(value: str, label: str) -> Optional[str]:
    if value == "null":
        return None
    if SHA256_RE.match(value) is None:
        refuse("telemetry-malformed",
               "%s is not a lowercase SHA-256 digest or null" % label)
    return value


def _parse_nonce_or_null(value: str) -> Optional[str]:
    if value == "null":
        return None
    if NONCE_RE.match(value) is None:
        refuse("telemetry-malformed",
               "run_nonce is not 32 lowercase hex characters or null")
    return value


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
    if values["schema"] != "2":
        refuse("telemetry-malformed", "schema is not 2")
    frames_key = "session_frames" if kind == "session" else "window_frames"
    wall_key = "session_wall_ns" if kind == "session" else "window_wall_ns"
    frames = parse_integer(values[frames_key], frames_key, 1, MAX_INTEGER)
    wall_ns = parse_integer(values[wall_key], wall_key, 1, MAX_INTEGER)
    run_mean_ns = parse_integer(values["run_mean_ns"], "run_mean_ns", 1,
                                MAX_INTEGER)
    fps_milli = parse_integer(values["fps_milli"], "fps_milli", 0,
                              MAX_INTEGER)
    window_cycles: Optional[int] = None
    if kind != "session":
        window_cycles = parse_integer(values["window_cycles"], "window_cycles",
                                      0, MAX_INTEGER)
    input_timeline_sha256: Optional[str] = None
    qualification: Optional[str] = None
    build_id: Optional[str] = None
    rom_sha256: Optional[str] = None
    hle_mask: Optional[int] = None
    run_nonce: Optional[str] = None
    guest_cycles: Optional[int] = None
    guest_instructions: Optional[int] = None
    semantic_digest: Optional[str] = None
    if kind == "session":
        digest = values["input_timeline_sha256"]
        if digest == "null":
            input_timeline_sha256 = None
        elif SHA256_RE.match(digest) is not None:
            input_timeline_sha256 = digest
        else:
            refuse("telemetry-malformed",
                   "input_timeline_sha256 is not a lowercase SHA-256 digest "
                   "or null")
        qualification = values["qualification"]
        if qualification not in QUALIFICATION_VALUES:
            refuse("telemetry-malformed",
                   "qualification is not off or canonical-v1")
        build_id = values["build_id"]
        if not build_id:
            refuse("telemetry-malformed", "build_id is empty")
        rom_sha256 = _parse_sha256_or_null(values["rom_sha256"], "rom_sha256")
        semantic_digest = _parse_sha256_or_null(values["semantic_digest"],
                                                "semantic_digest")
        if values["hle_mask"] != "null":
            hle_mask = parse_integer(values["hle_mask"], "hle_mask", 0, 32767)
        run_nonce = _parse_nonce_or_null(values["run_nonce"])
        if values["guest_cycles"] != "null":
            guest_cycles = parse_integer(values["guest_cycles"],
                                         "guest_cycles")
        if values["guest_instructions"] != "null":
            guest_instructions = parse_integer(values["guest_instructions"],
                                               "guest_instructions")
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
        "window_cycles": window_cycles,
        "run_mean_ns": run_mean_ns,
        "fps_milli": fps_milli,
        "input_timeline_sha256": input_timeline_sha256,
        "qualification": qualification,
        "build_id": build_id,
        "rom_sha256": rom_sha256,
        "hle_mask": hle_mask,
        "run_nonce": run_nonce,
        "guest_cycles": guest_cycles,
        "guest_instructions": guest_instructions,
        "semantic_digest": semantic_digest,
        "audio_sink": values["audio_sink"],
        "audio_offered": offered,
        "audio_accepted": accepted,
        "audio_shortfall": shortfall,
        "audio_dropped": dropped,
        "audio_status": status,
        "audio_underrun_likely": underrun,
        "audio_occupancy_min": occupancy,
    }


def window_ratio(cycles: int, wall_ns: int) -> Fraction:
    """The exact master-cycles-per-monotonic-second ratio."""
    return Fraction(cycles * 1_000_000_000, wall_ns * MASTER_CLOCK_HZ)


def is_native(cycles: int, wall_ns: int) -> bool:
    """Exact cross-multiplication: cycles * 1e9 >= wall_ns * master clock."""
    return cycles * 1_000_000_000 >= wall_ns * MASTER_CLOCK_HZ


def _window_dict(windows: Sequence[Dict[str, Any]], label: str,
                 frames: int, cycles: int, wall_ns: int) -> Dict[str, Any]:
    """Sum the four audio counters over the same windows as the frame totals.

    The audio counters are measured-window totals, never the session totals;
    the sink is the one every selected window reported.
    """
    audio_sink = windows[-1]["audio_sink"] if windows else "none"
    return {
        "label": label,
        "frames": frames,
        "cycles": cycles,
        "wall_ns": wall_ns,
        "audio_sink": audio_sink,
        "audio_offered": sum(window["audio_offered"] for window in windows),
        "audio_accepted": sum(window["audio_accepted"] for window in windows),
        "audio_shortfall": sum(window["audio_shortfall"] for window in windows),
        "audio_dropped": sum(window["audio_dropped"] for window in windows),
    }


def measured_window(windows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Discard the first 300-frame window and sum the measured remainder."""
    if len(windows) < 4 or any(window["frames"] != WINDOW_FRAMES
                               for window in windows):
        refuse("unmeasured-short-session",
               "the measured run needs at least four %d-frame windows" %
               WINDOW_FRAMES)
    measured = windows[1:]
    frames = sum(window["frames"] for window in measured)
    cycles = sum(window["window_cycles"] for window in measured)
    wall_ns = sum(window["wall_ns"] for window in measured)
    if frames < MEASURED_WINDOW_FRAMES:
        refuse("unmeasured-short-session",
               "the measured window has %d frames, below %d" %
               (frames, MEASURED_WINDOW_FRAMES))
    return _window_dict(measured, "measured", frames, cycles, wall_ns)


def comparability_window(windows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Sum exactly two 300-frame windows and label the result comparability."""
    if len(windows) != 2 or any(window["frames"] != WINDOW_FRAMES
                                for window in windows):
        refuse("unmeasured-short-session",
               "the comparability run needs exactly two %d-frame windows" %
               WINDOW_FRAMES)
    frames = sum(window["frames"] for window in windows)
    cycles = sum(window["window_cycles"] for window in windows)
    wall_ns = sum(window["wall_ns"] for window in windows)
    if frames != COMPARABILITY_FRAMES:
        refuse("unmeasured-short-session",
               "the comparability window has %d frames, not %d" %
               (frames, COMPARABILITY_FRAMES))
    return _window_dict(windows, "comparability", frames, cycles, wall_ns)


def window_verdict(window: Dict[str, Any]) -> str:
    """The exact per-run verdict: native or shortfall, never a display string."""
    if window.get("label") == "comparability":
        return "comparability"
    return "native" if is_native(window["cycles"], window["wall_ns"]) \
        else "shortfall"


def window_lines(text: str) -> List[Dict[str, Any]]:
    """Parse every kind=window line in the selected stream."""
    windows = []
    for line in find_telemetry_lines(text):
        parsed = parse_telemetry_line(line)
        if parsed["kind"] == "window":
            windows.append(parsed)
    return windows


def performance_options(audio_driver: str) -> Dict[str, Any]:
    """The pinned option table with the selected audio driver."""
    options: Dict[str, Any] = dict(PERFORMANCE_OPTIONS)
    options["audio_driver"] = audio_driver
    return options


def _option_off(value: Any) -> bool:
    if isinstance(value, bool):
        return not value
    return str(value).strip().lower() in ("false", "0", "0.0", "off")


def _option_zero(value: Any) -> bool:
    if isinstance(value, bool):
        return not value
    try:
        return float(value) == 0.0
    except (TypeError, ValueError):
        return False


def classify_pacing(options: Dict[str, Any]) -> str:
    """Classify a run's pacing from its read-back options, exactly."""
    all_off = all(_option_off(options.get(key, "false"))
                  for key in PACING_OFF_FLAGS)
    all_zero = all(_option_zero(options.get(key, 0))
                   for key in PACING_ZERO_FIELDS)
    if all_off and all_zero:
        return "uncapped"
    if not _option_off(options.get("audio_sync", "false")) or \
            not _option_off(options.get("audio_rate_control", "false")):
        return "audio-paced"
    return "vsync-paced"


def _digest_option_value(value: Any) -> str:
    """Canonical text for a digest field so ``0`` and ``0.0`` hash alike."""
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip()
    try:
        number = float(text)
    except (TypeError, ValueError):
        return text
    if number.is_integer():
        return str(int(number))
    return repr(number)


def pacing_options_digest(options: Dict[str, Any]) -> str:
    """SHA-256 over the sorted, normalized key=value lines of an option table."""
    payload = "".join("%s=%s\n" % (key, _digest_option_value(options[key]))
                      for key in sorted(options))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


CONFIG_LINE_RE = re.compile(r'^([A-Za-z0-9_]+) = "(.*)"$')


def _option_value_matches(actual: str, expected: Any) -> bool:
    """Compare a read-back value with the pinned value, normalizing 0 and 0.0."""
    if isinstance(expected, bool):
        return actual.strip().lower() == ("true" if expected else "false")
    if isinstance(expected, (int, float)):
        try:
            return float(actual) == float(expected)
        except (TypeError, ValueError):
            return False
    return actual == str(expected)


def read_pacing_options(config_path: Path,
                        audio_driver: Optional[str]) -> Dict[str, str]:
    """Read back every performance-relevant option from the generated config.

    Every key in the pinned table must appear exactly once with its pinned
    value; a missing or different key is ``unmeasured-option-missing``.

    This reads the config file the kit itself just wrote, not the frontend's
    effective options after launch. It therefore proves the generated file is
    self-consistent and classifies as uncapped; it does not prove that the
    frontend or driver honored those values. That observation remains the
    manual "Real RetroArch option delivery and readback" gate in
    ``73-VALIDATION.md`` until it is automated.
    """
    driver = audio_driver or DECK_DEFAULT_AUDIO_DRIVER
    text = read_text_bounded(config_path, 1024 * 1024, "config")
    values: Dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = CONFIG_LINE_RE.match(line)
        if match is None:
            refuse("unmeasured-option-missing",
                   "the config line is not key = \"value\"")
        key, value = match.group(1), match.group(2)
        if key in values:
            refuse("unmeasured-option-missing", "%s appears twice" % key)
        values[key] = value
    expected = performance_options(driver)
    for key, value in expected.items():
        if key not in values:
            refuse("unmeasured-option-missing", "%s is missing" % key)
        if not _option_value_matches(values[key], value):
            refuse("unmeasured-option-missing",
                   "%s is %r, not %r" % (key, values[key], value))
    return {key: values[key] for key in expected}


def manifest_path() -> Path:
    """The tracked manifest beside the kit or in ``contracts/``.

    The package path is checked first so a packaged kit reads its own copy; a
    repository checkout falls through to ``contracts/workload-manifest.txt``.
    A missing, symlinked, or non-regular candidate is not the manifest.
    """
    candidates = (
        KIT_PATH.parent / "workload-manifest.txt",
        KIT_PATH.parent.parent / "contracts" / "workload-manifest.txt",
    )
    for candidate in candidates:
        try:
            info = candidate.lstat()
        except OSError:
            continue
        if stat.S_ISLNK(info.st_mode):
            continue
        if stat.S_ISREG(info.st_mode):
            return candidate
    refuse("manifest-missing",
           "no workload manifest beside the kit or in contracts/")


def parse_manifest(text: str) -> Dict[str, str]:
    """Parse the canonical ``key=value`` manifest strictly.

    Each line splits on the first ``=`` so a value may contain one (the
    ``schedule`` line does). Blank lines, duplicate keys, unknown keys, and any
    order other than ``MANIFEST_KEYS`` are refused.
    """
    values: Dict[str, str] = {}
    order: List[str] = []
    for line in text.splitlines():
        if not line:
            refuse("manifest-malformed", "the manifest has a blank line")
        if "=" not in line:
            refuse("manifest-malformed",
                   "a manifest line is not key=value")
        key, value = line.split("=", 1)
        if key in values:
            refuse("manifest-malformed", "%s appears twice" % key)
        if key not in MANIFEST_KEYS:
            refuse("manifest-malformed", "unknown manifest key %s" % key)
        values[key] = value
        order.append(key)
    if tuple(order) != MANIFEST_KEYS:
        refuse("manifest-order",
               "the manifest keys are not the documented order")
    return values


def manifest_values() -> Dict[str, str]:
    """Read and parse the tracked (or packaged) manifest once."""
    path = manifest_path()
    text = read_text_bounded(path, MANIFEST_LIMIT, "manifest")
    return parse_manifest(text)


def workload_identity_from_values(values: Dict[str, str]) -> str:
    """Hash parsed manifest values with the canonical domain and layout."""
    lines = ["%s=%s" % (key, values[key]) for key in MANIFEST_KEYS]
    digest = hashlib.sha256()
    digest.update((WORKLOAD_DOMAIN + "\n").encode("utf-8"))
    digest.update("\n".join(lines).encode("utf-8"))
    return digest.hexdigest()


def workload_identity() -> str:
    """The canonical ``workload_id`` computed from the tracked manifest.

    The manifest is the auditable identity: the domain and the newline-joined
    ``key=value`` lines in ``MANIFEST_KEYS`` order are hashed, so a changed line
    changes the id and a reordered or duplicated key refuses.
    """
    return workload_identity_from_values(manifest_values())


# The source revision embedded in a build id. The manifest records the
# source-only identity ``<version>+g<12hex>.s<12hex>``. The running core's
# ``library_version`` is compiler-specific, so its fingerprint suffix may
# differ; only the revision segment binds the core to the manifest.
BUILD_ID_REVISION_RE = re.compile(r"\+g([0-9a-f]{12})\.s[0-9a-f]{12}$")


def build_id_revision(value: str) -> str:
    """The 12-hex source revision embedded in a build id.

    A missing or malformed value refuses ``build-id-mismatch``: the block or
    session cannot be bound to the manifest.
    """
    match = BUILD_ID_REVISION_RE.search(value or "")
    if match is None:
        refuse("build-id-mismatch",
               "the build id does not embed g<12hex>.s<12hex>")
    return match.group(1)


def parse_recipe(text: str) -> Dict[str, str]:
    """Parse the tracked ``key=value`` build recipe strictly.

    Each line splits on the first ``=`` so a value may contain one (the rebuild
    command does). Blank lines, duplicate keys, unknown keys, and any order
    other than ``RECIPE_KEYS`` are refused.
    """
    values: Dict[str, str] = {}
    order: List[str] = []
    for line in text.splitlines():
        if not line:
            refuse("recipe-malformed", "the recipe has a blank line")
        if "=" not in line:
            refuse("recipe-malformed", "a recipe line is not key=value")
        key, value = line.split("=", 1)
        if key in values:
            refuse("recipe-malformed", "%s appears twice" % key)
        if key not in RECIPE_KEYS:
            refuse("recipe-malformed", "unknown recipe key %s" % key)
        values[key] = value
        order.append(key)
    if tuple(order) != RECIPE_KEYS:
        refuse("recipe-order", "the recipe keys are not the documented order")
    return values


def _git_bytes(source_root: Path, args: Sequence[str],
               label: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            ["git", "-C", str(source_root)] + list(args),
            capture_output=True, timeout=60.0, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        refuse(label, "git %s failed (%s)" %
               (args[0], exc.__class__.__name__))


def verify_recipe(recipe_path: Path, source_root: Path,
                  manifest_path_override: Optional[Path] = None) -> Dict[str, str]:
    """Verify one tracked recipe against the checkout and its manifest.

    The recipe is a claim about a build; every field that can go stale is
    re-derived here. The revision must be a commit, the image digest must match
    ``scripts/linux-lane.sh``, the kit hash must match the recorded revision's
    blob, the build id must embed that revision, and the rebuild command must be
    the canonical command. The manifest build id must agree with the recipe.
    """
    text = read_text_bounded(recipe_path, RECIPE_LIMIT, "recipe")
    values = parse_recipe(text)
    if values["recipe_domain"] != RECIPE_DOMAIN:
        refuse("recipe-domain",
               "recipe_domain is %r" % values["recipe_domain"])
    if values["source_state"] != "clean" or values["dirty_diff_sha256"] != "null":
        refuse("recipe-dirty", "the recipe records a dirty source tree")
    revision = values["source_revision"]
    if not HEX40_RE.match(revision):
        refuse("recipe-revision-missing",
               "source_revision is not 40 lowercase hex")
    checked = _git_bytes(source_root,
                         ["cat-file", "-e", revision + "^{commit}"],
                         "recipe-revision-missing")
    if checked.returncode != 0:
        refuse("recipe-revision-missing",
               "the source revision is not a commit in this checkout")
    image = values["image_index_digest"]
    if not RECIPE_IMAGE_RE.match(image):
        refuse("recipe-image-stale",
               "image_index_digest is not sha256:<64 lowercase hex>")
    lane_path = source_root / "scripts" / "linux-lane.sh"
    try:
        lane_text = lane_path.read_text(encoding="utf-8")
    except OSError:
        refuse("recipe-image-stale", "scripts/linux-lane.sh is unreadable")
    lane_match = LANE_IMAGE_RE.search(lane_text)
    if lane_match is None or ("sha256:" + lane_match.group(1)) != image:
        refuse("recipe-image-stale",
               "the recipe image digest differs from scripts/linux-lane.sh")
    kit = values["kit_sha256"]
    if not HEX64_RE.match(kit):
        refuse("recipe-kit-stale", "kit_sha256 is not 64 lowercase hex")
    shown = _git_bytes(source_root,
                       ["show", revision + ":scripts/deck-qualification.py"],
                       "recipe-kit-stale")
    if shown.returncode != 0:
        refuse("recipe-kit-stale",
               "the kit blob is not in the recorded revision")
    if hashlib.sha256(shown.stdout).hexdigest() != kit:
        refuse("recipe-kit-stale",
               "the recipe kit hash differs from the recorded revision")
    build_id = values["build_id"]
    if not build_id:
        refuse("recipe-build-id-missing", "build_id is empty")
    build_match = RECIPE_BUILD_ID_RE.match(build_id)
    if build_match is None or not revision.startswith(build_match.group(1)):
        refuse("recipe-build-id-stale",
               "the build id revision is not a prefix of source_revision")
    command = values["rebuild_command"]
    if not command:
        refuse("recipe-command-missing", "rebuild_command is empty")
    if command != REBUILD_COMMAND:
        refuse("recipe-command-stale",
               "rebuild_command is not the canonical command")
    target = manifest_path_override or manifest_path()
    try:
        manifest_text = read_text_bounded(target, MANIFEST_LIMIT, "manifest")
        manifest = parse_manifest(manifest_text)
    except KitError:
        refuse("recipe-manifest-mismatch",
               "the manifest is missing or malformed")
    if manifest["build_id"] != build_id:
        refuse("recipe-manifest-mismatch",
               "the recipe build_id differs from the manifest build_id")
    return values


def verify_recipe_command(args: argparse.Namespace) -> int:
    recipe = Path(args.recipe)
    source_root = Path(args.source_root).resolve()
    manifest = Path(args.manifest) if args.manifest else None
    values = verify_recipe(recipe, source_root, manifest)
    print("recipe: valid source_revision=%s build_id=%s" %
          (values["source_revision"], values["build_id"]))
    return 0


def combine_runs(runs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Apply the pre-declared three-run rule over exact ratios."""
    if len(runs) != 3:
        refuse("runs-invalid", "the combination needs exactly three runs")
    identities = {run["workload_id"] for run in runs}
    if len(identities) != 1:
        refuse("workload-id-mismatch",
               "the runs do not share one workload_id")
    for run in runs:
        if run["pacing"] != "uncapped":
            refuse("unmeasured-pacing",
                   "a combined run is not uncapped")
        # A comparability block produces no verdict and a short block never
        # reached the measured window, so neither may feed the three-run rule.
        if run.get("window_verdict") == "comparability" or \
                run.get("measured_frames", 0) < MEASURED_WINDOW_FRAMES:
            refuse("runs-invalid",
                   "a combined run is not a measured window")
    nonces = {run.get("run_nonce") for run in runs}
    if len(nonces) != 3:
        refuse("run-nonce-duplicate",
               "the three runs do not have distinct nonces")
    ratios = sorted(window_ratio(run["measured_cycles"],
                                 run["measured_wall_ns"]) for run in runs)
    minimum, median, maximum = ratios[0], ratios[1], ratios[2]
    if minimum >= Fraction(1):
        verdict = "native"
    elif median >= Fraction(1) and minimum >= Fraction(99, 100):
        verdict = "native within 1%"
    elif maximum < Fraction(99, 100):
        verdict = "shortfall"
    else:
        verdict = "indeterminate"
    return {"verdict": verdict, "min": minimum, "median": median,
            "max": maximum}


def derive_rates(frames: int, wall_ns: int) -> Tuple[int, str, str]:
    fps_milli = frames * 1000000 // max(1, wall_ns // 1000000)
    guest_fps = frames * 1_000_000_000.0 / wall_ns
    realtime_ratio = (
        (frames * FRAME_CYCLES / float(REALTIME_CYCLES_PER_SECOND)) /
        (wall_ns / 1_000_000_000.0))
    return fps_milli, "%.3f" % guest_fps, "%.3f" % realtime_ratio


LIBRETRO_LOG_PREFIX = "[libretro INFO] "


def strip_retroarch_prefix(line: str) -> str:
    """Drop the frontend's log prefix so the core's line is recognisable."""
    if line.startswith(LIBRETRO_LOG_PREFIX):
        return line[len(LIBRETRO_LOG_PREFIX):]
    return line


def find_telemetry_lines(text: str) -> List[str]:
    lines = []
    for line in text.splitlines():
        stripped = strip_retroarch_prefix(line)
        if stripped.startswith(TELEMETRY_PREFIX):
            lines.append(stripped)
    return lines


def telemetry_stream(startup_log: Optional[Path],
                     file_log: Optional[Path]) -> Tuple[str, str]:
    """Pick the stream that carries telemetry, never merging both.

    The configured file log is preferred; the captured stdout is the fallback
    (RetroArch may log to stdout and leave the file empty). Reading only one
    stream means a line written to both is never counted twice.
    """
    for path in (file_log, startup_log):
        if path is None:
            continue
        try:
            text = read_text_bounded(path, LOG_LIMIT, "log")
        except KitError as exc:
            # A missing stream is the normal "try the other one" case; every
            # other refusal (symlink, non-regular, oversized) must surface.
            if exc.code == "log-missing":
                continue
            raise
        except OSError:
            # A stream that cannot be stat-ed or opened is treated like a
            # missing one: try the other stream, and let the session-line
            # refusal name the real failure if neither carries telemetry.
            continue
        if find_telemetry_lines(text):
            return text, str(path)
    return "", ""


def single_session_line(text: str) -> Dict[str, Any]:
    sessions = []
    for line in find_telemetry_lines(text):
        parsed = parse_telemetry_line(line)
        if parsed["kind"] == "session":
            sessions.append(parsed)
    if not sessions:
        refuse(UNMEASURED_MISSING_SESSION, "no kind=session telemetry line")
    if len(sessions) > 1:
        refuse("session-line-multiple", "more than one kind=session line")
    return sessions[0]


def read_log_text(path: Path) -> str:
    lstat_regular(path, "log")
    if path.stat().st_size > LOG_LIMIT:
        refuse("log-too-large", "log exceeds %d bytes" % LOG_LIMIT)
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


class _RetroSystemInfo(ctypes.Structure):
    _fields_ = [
        ("library_name", ctypes.c_char_p),
        ("library_version", ctypes.c_char_p),
        ("valid_extensions", ctypes.c_char_p),
        ("need_fullpath", ctypes.c_bool),
        ("block_extract", ctypes.c_bool),
    ]


def core_library_version(core: Path) -> str:
    """Read library_version from the exact module the digest covers.

    The frontend does not log a '[Core] Version:' line on every build, so the
    version is taken from the module itself: load it and ask libretro. The
    digest check has already bound these exact bytes before this runs.
    """
    try:
        library = ctypes.CDLL(str(core))
        info = _RetroSystemInfo()
        entry = library.retro_get_system_info
        entry.argtypes = [ctypes.POINTER(_RetroSystemInfo)]
        entry.restype = None
        entry(ctypes.byref(info))
    except (OSError, AttributeError):
        refuse("core-version-unreadable",
               "the core module does not expose retro_get_system_info")
    raw = info.library_version
    if not raw:
        refuse("core-version-unreadable",
               "the core reports no library version")
    value = raw.decode("utf-8", "replace").strip()
    if not value.startswith(EXPECTED_CORE_VERSION):
        refuse("core-version-mismatch",
               "core version does not start with %s" % EXPECTED_CORE_VERSION)
    return value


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


def read_psi_cpu(root: Path = Path("/")) -> Optional[float]:
    """The host's PSI ``cpu`` ``some avg10`` value, or ``None``.

    A missing file, a missing ``some`` line, or a malformed value is ``None``,
    never zero: an absent measurement must not read as idle pressure.
    """
    path = Path(root) / "proc/pressure/cpu"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        if not line.startswith("some "):
            continue
        for token in line.split()[1:]:
            if token.startswith("avg10="):
                try:
                    return float(token.split("=", 1)[1])
                except (TypeError, ValueError):
                    return None
        return None
    return None


def host_load_samples(retained: int = 5,
                      interval: float = 1.0) -> List[float]:
    """Take ``retained + 1`` normalized load samples and discard the first.

    The discarded warm-up sample keeps the retained set from describing the
    moment the kit started. Each sample is ``load1 / max(1, cpu_count)``.
    """
    samples: List[float] = []
    for index in range(retained + 1):
        if index:
            time.sleep(interval)
        samples.append(os.getloadavg()[0] /
                       float(max(1, os.cpu_count() or 1)))
    return samples[1:]


def _host_os_release_values(path: Path) -> Dict[str, str]:
    values: Dict[str, str] = {}
    try:
        if not path.is_file() or path.is_symlink():
            return values
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return values
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def host_os_release(path: Path = Path("/run/host/os-release")) -> Dict[str, str]:
    """The host OS from ``/run/host/os-release``, not the Flatpak runtime.

    Inside the Flatpak, ``/etc/os-release`` describes the runtime. The host's
    identity crosses through the special ``/run/host/os-release`` mount. An
    absent or unreadable file records ``unavailable`` for both fields.
    """
    values = _host_os_release_values(Path(path))
    return {
        "host_os_id": values.get("ID") or "unavailable",
        "host_os_version": values.get("VERSION_ID") or "unavailable",
    }


def _ini_sections(text: str) -> Dict[str, Dict[str, str]]:
    sections: Dict[str, Dict[str, str]] = {}
    current: Optional[Dict[str, str]] = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            current = sections.setdefault(stripped[1:-1].strip(), {})
            continue
        if current is None or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        current[key.strip()] = value.strip()
    return sections


def flatpak_identity(path: Path = Path("/.flatpak-info")) -> Dict[str, str]:
    """The running Flatpak app/runtime identity, or ``unavailable``.

    ``flatpak_ref`` is ``name/arch/branch`` from ``[Application]`` and
    ``[Instance]``; ``flatpak_commit`` is the app commit. This describes the
    running app, never the host OS.
    """
    try:
        if not Path(path).is_file() or Path(path).is_symlink():
            return {"flatpak_ref": "unavailable",
                    "flatpak_commit": "unavailable"}
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"flatpak_ref": "unavailable",
                "flatpak_commit": "unavailable"}
    sections = _ini_sections(text)
    app = sections.get("Application", {})
    instance = sections.get("Instance", {})
    name = app.get("name")
    arch = instance.get("arch")
    branch = instance.get("branch")
    commit = instance.get("app-commit")
    if not name or not arch or not branch:
        ref = "unavailable"
    else:
        ref = "%s/%s/%s" % (name, arch, branch)
    return {"flatpak_ref": ref,
            "flatpak_commit": commit or "unavailable"}


def kernel_release() -> str:
    """The host kernel release; the sandbox shares the host kernel."""
    return platform.release() or "unavailable"


def power_source(root: Path = Path("/")) -> str:
    """``ac``, ``battery``, or ``unknown`` from the host power supplies."""
    base = Path(root) / "sys/class/power_supply"
    try:
        entries = sorted(base.iterdir())
    except OSError:
        return "unknown"
    battery = False
    for entry in entries:
        try:
            kind = (entry / "type").read_text(
                encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if kind == "Battery":
            battery = True
            continue
        if kind in ("Mains", "USB", "USB_C"):
            try:
                online = (entry / "online").read_text(
                    encoding="utf-8", errors="replace").strip()
            except OSError:
                continue
            if online == "1":
                return "ac"
    return "battery" if battery else "unknown"


def session_mode(env: Optional[Dict[str, str]] = None) -> str:
    """``gaming``, ``desktop``, or ``unknown`` from the session environment."""
    values = os.environ if env is None else env
    desktop = (values.get("XDG_CURRENT_DESKTOP") or "") + " " + \
        (values.get("DESKTOP_SESSION") or "")
    if values.get("GAMESCOPE_WAYLAND_DISPLAY") or \
            "gamescope" in desktop.lower():
        return "gaming"
    if (values.get("XDG_CURRENT_DESKTOP") or "").strip() or \
            (values.get("DESKTOP_SESSION") or "").strip():
        return "desktop"
    return "unknown"


def refresh_hz(text: str) -> str:
    """The measured monitor rate from the RetroArch log, or ``unavailable``."""
    match = re.search(
        r"\[Video\] Average monitor Hz:\s*([0-9]+(?:\.[0-9]+)?)", text)
    if match is None:
        return "unavailable"
    return match.group(1)


def host_condition(root: Path = Path("/"),
                   samples: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """The measured host condition block.

    ``samples`` is the retained normalized-load sample set. ``None`` samples the
    host (five retained samples at one-second intervals); an empty list records
    ``unavailable`` rather than a fabricated zero. The raw PSI and raw load
    maximum travel under private keys so the idle verdict can compare the raw
    sample while the record keeps fixed-precision strings.
    """
    psi_raw = read_psi_cpu(root)
    if samples is None:
        retained = host_load_samples()
    else:
        retained = list(samples)
    host: Dict[str, Any] = {
        "psi_cpu_some_avg10": ("unavailable" if psi_raw is None
                               else "%.2f" % psi_raw),
        "_psi_raw": psi_raw,
    }
    if retained:
        host["load_norm_min"] = "%.3f" % min(retained)
        host["load_norm_median"] = "%.3f" % sorted(retained)[len(retained) // 2]
        host["load_norm_max"] = "%.3f" % max(retained)
        host["load_norm_spread"] = "%.3f" % (max(retained) - min(retained))
        host["_load_max_raw"] = max(retained)
    else:
        for key in ("load_norm_min", "load_norm_median", "load_norm_max",
                    "load_norm_spread"):
            host[key] = "unavailable"
        host["_load_max_raw"] = None
    return host


def read_scaling_governor(root: Path = Path("/")) -> str:
    """The first readable ``cpu0`` cpufreq governor line, or ``unavailable``.

    A missing, symlinked, or unreadable file is ``unavailable``, never a
    fabricated value. The first non-empty line is the recorded governor.
    """
    path = Path(root) / "sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"
    try:
        if not path.is_file() or path.is_symlink():
            return "unavailable"
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "unavailable"
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return "unavailable"


def read_scaling_cur_freq_mhz(root: Path = Path("/")) -> str:
    """The ``cpu0`` current frequency in integer MHz, or ``unavailable``.

    The kernel reports ``scaling_cur_freq`` in kHz. A missing, unreadable, or
    malformed value is ``unavailable``, never a fabricated zero.
    """
    path = Path(root) / "sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"
    try:
        if not path.is_file() or path.is_symlink():
            return "unavailable"
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "unavailable"
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            khz = int(stripped, 10)
        except ValueError:
            return "unavailable"
        if khz < 0:
            return "unavailable"
        return str(khz // 1000)
    return "unavailable"


def read_power_profile(executable: Optional[str] = None) -> str:
    """The ``powerprofilesctl get`` value, or ``unavailable``.

    ``executable`` is a test seam; production resolves ``powerprofilesctl`` on
    ``PATH``. An absent command, a non-zero exit, or empty output is
    ``unavailable``, never a fabricated value.
    """
    command = executable if executable is not None else shutil.which(
        "powerprofilesctl")
    if not command:
        return "unavailable"
    try:
        completed = subprocess.run(
            [command, "get"], capture_output=True, text=True, timeout=5.0,
            check=False)
    except (OSError, subprocess.SubprocessError):
        return "unavailable"
    if completed.returncode != 0:
        return "unavailable"
    text = completed.stdout.strip()
    if not text:
        return "unavailable"
    return text.splitlines()[0].strip() or "unavailable"


def host_record(samples: Optional[Sequence[float]] = None,
                root: Path = Path("/"),
                powerprofilesctl: Optional[str] = None) -> Dict[str, Any]:
    """The full pre-launch host block: probes, load samples, and defaults.

    ``refresh_hz`` and ``kit_cpu_wall`` are filled after the run: the refresh
    value is parsed from the log and the CPU/wall ratio spans the measured run.
    The governor, current frequency, and power profile are measured here; an
    absent probe records ``unavailable`` rather than a fabricated zero.
    """
    host = host_condition(root=root, samples=samples)
    host.update(host_os_release())
    host.update(flatpak_identity())
    host["kernel_release"] = kernel_release()
    host["session_mode"] = session_mode()
    host["power_source"] = power_source()
    host["refresh_hz"] = "unavailable"
    host["kit_cpu_wall"] = "unavailable"
    host["scaling_governor"] = read_scaling_governor(root)
    host["scaling_cur_freq_mhz"] = read_scaling_cur_freq_mhz(root)
    host["power_profile"] = read_power_profile(powerprofilesctl)
    return host


def idle_verdict(psi_raw: Optional[float], load_max_raw: Optional[float],
                 kit_cpu_wall: Optional[float]) -> str:
    """``measured`` only when every pre-declared idle threshold holds.

    PSI may be absent (``None``) and still count as measured; load and CPU/wall
    may not. A raw value above a threshold fails even when its formatted string
    would round down.
    """
    if psi_raw is not None and psi_raw > IDLE_PSI_MAX:
        return UNMEASURED_HOST_CONTENDED
    if load_max_raw is None or load_max_raw > IDLE_LOAD_MAX:
        return UNMEASURED_HOST_CONTENDED
    if kit_cpu_wall is None or kit_cpu_wall > IDLE_KIT_CPU_WALL_MAX:
        return UNMEASURED_HOST_CONTENDED
    return "measured"


def _copy_session_audio(fields: Dict[str, Any],
                        session: Dict[str, Any]) -> None:
    """Copy the session-total audio counters into a control/rehearsal block."""
    fields["audio_sink"] = session.get("audio_sink", "none")
    fields["audio_offered"] = session.get("audio_offered", 0)
    fields["audio_accepted"] = session.get("audio_accepted", 0)
    fields["audio_shortfall"] = session.get("audio_shortfall", 0)
    fields["audio_dropped"] = session.get("audio_dropped", 0)


def session_fields(session: Dict[str, Any], window: Optional[Dict[str, Any]],
                   kit_sha: str, core_sha: str, core_version: str,
                   fixture_sha: str, retroarch: str, model: str,
                   host: Dict[str, Any], audio_latency: Any, time_bound: int,
                   mode: str, session_source: str, pacing: str,
                   audio_driver: str, run_nonce: Optional[str],
                   result: str = "pass") -> Dict[str, Any]:
    """Build the observation fields, and the verdict fields for qualification.

    ``mode="qualification"`` requires a core-sourced session that echoes the
    canonical workload; control and rehearsal observe only. Every mode carries
    the measured host block, so a rehearsal or control still says what the host
    was.
    """
    fps_milli, guest_fps, realtime_ratio = derive_rates(
        session["frames"], session["wall_ns"])
    if fps_milli != session["fps_milli"]:
        refuse("fps-mismatch",
               "the session fps_milli disagrees with frames and wall_ns")
    fields: Dict[str, Any] = {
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
        "retroarch_version": retroarch,
        "deck_model": model,
        "audio_latency": audio_latency,
        "time_bound_s": time_bound,
        "session_source": session_source,
        "audio_driver": audio_driver,
    }
    for key in HOST_RECORD_FIELDS:
        fields[key] = host.get(key, "unavailable")
    if mode == "control":
        # A control run observes. A synthesized session is accepted here, but
        # CONTROL_SUMMARY_FIELDS carries no verdict, pacing, measured-window or
        # qualification field, so it can never reach the verdict. Its audio
        # counters are the session totals the line reported.
        if session_source not in ("core", "windows"):
            refuse("unmeasured-session-source",
                   "the control session source is not core or windows")
        _copy_session_audio(fields, session)
        return fields
    if mode == "rehearsal":
        # A canned log is observation only and cannot qualify.
        _copy_session_audio(fields, session)
        return fields
    if mode not in ("qualification", "observation"):
        refuse("mode-invalid", "unknown session mode %r" % mode)
    if session_source != "core":
        refuse("unmeasured-session-source",
               "the qualification session source is not core")
    qualification = session.get("qualification")
    digest = session.get("input_timeline_sha256")
    if qualification != "canonical-v1" or digest is None:
        refuse("unmeasured-option-missing",
               "the session did not echo the canonical qualification option")
    if digest != EXPECTED_INPUT_TIMELINE_SHA256:
        refuse("unmeasured-timeline-mismatch",
               "timeline_mismatch: %s is not the pinned digest" % digest)
    manifest = manifest_values()
    # The manifest is the source-only identity authority. The session echoes the
    # running core's compiler-specific ``library_version``, so bind only the
    # embedded source revision: a different revision refuses, while a different
    # compiler fingerprint suffix is accepted and recorded beside workload_id.
    if build_id_revision(session.get("build_id") or "") != \
            build_id_revision(manifest["build_id"]):
        refuse("build-id-mismatch",
               "the session build id embeds a different source revision")
    if session.get("rom_sha256") != fixture_sha:
        refuse("rom-digest-mismatch",
               "the session ROM digest differs from the pinned fixture digest")
    if session.get("hle_mask") != expected_hle_mask():
        refuse("hle-mask-mismatch",
               "the session HLE mask differs from the profile-derived mask")
    if session.get("run_nonce") != run_nonce:
        refuse("nonce-mismatch",
               "the session nonce differs from this run's nonce")
    guest_cycles = session.get("guest_cycles")
    guest_instructions = session.get("guest_instructions")
    session_frames = session["frames"]
    if (guest_cycles is None or
            not (session_frames - 1) * FRAME_CYCLES <= guest_cycles
            <= session_frames * FRAME_CYCLES or
            guest_instructions is None or guest_instructions <= 0 or
            guest_instructions > guest_cycles):
        refuse("guest-work-inconsistent",
               "the session guest-work counters are missing or inconsistent")
    if session.get("semantic_digest") is None:
        refuse("semantic-digest-missing",
               "the session did not report a semantic digest")
    if window is None:
        refuse("unmeasured-short-session",
               "the run has no measured window")
    fields["workload_id"] = workload_identity()
    fields["input_timeline_sha256"] = digest
    # The core's compiler-specific build id is recorded beside the source-only
    # workload_id; it is never hashed into the identity.
    fields["build_id"] = session["build_id"]
    fields["rom_sha256"] = session["rom_sha256"]
    fields["hle_mask"] = session["hle_mask"]
    fields["guest_cycles"] = guest_cycles
    fields["guest_instructions"] = guest_instructions
    fields["semantic_digest"] = session["semantic_digest"]
    fields["pacing"] = pacing
    fields["measured_frames"] = window["frames"]
    fields["measured_cycles"] = window["cycles"]
    fields["measured_wall_ns"] = window["wall_ns"]
    fields["window_ratio"] = "%.6f" % float(
        window_ratio(window["cycles"], window["wall_ns"]))
    # The audio counters are the measured-window totals, never the session
    # totals the session line carries.
    fields["audio_sink"] = window["audio_sink"]
    fields["audio_offered"] = window["audio_offered"]
    fields["audio_accepted"] = window["audio_accepted"]
    fields["audio_shortfall"] = window["audio_shortfall"]
    fields["audio_dropped"] = window["audio_dropped"]
    fields["session_source"] = "core"
    if mode == "observation":
        # An observation-only run records the identity and the audio evidence
        # but never a qualification label or a verdict.
        return fields
    fields["qualification"] = qualification
    fields["window_verdict"] = window_verdict(window)
    fields["decision_rule"] = DECISION_RULE
    return fields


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


def write_retroarch_config(work: Path, video_driver: Optional[str] = None,
                           input_driver: Optional[str] = None,
                           audio_driver: Optional[str] = None,
                           command_port: Optional[int] = None,
                           remote_port: Optional[int] = None) -> Path:
    if command_port is None:
        command_port = free_udp_port()
    if remote_port is None:
        remote_port = free_udp_port()
        while remote_port == command_port:
            remote_port = free_udp_port()
    for name, port in (("command_port", command_port),
                       ("remote_port", remote_port)):
        if isinstance(port, bool) or not 1 <= port <= 65535:
            refuse("port-invalid", "%s is not a UDP port" % name)
    directories = {
        "savefile_directory": work / "saves",
        "savestate_directory": work / "states",
        "system_directory": work / "system",
        "screenshot_directory": work / "screenshots",
        "cache_directory": work / "cache",
    }
    # The frontend also writes into these; create them here so the isolation
    # guarantee never depends on RetroArch creating a directory or falling
    # back to a host default.
    for directory in list(directories.values()) + [work / "config",
                                                   work / "playlists"]:
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            refuse("work-unwritable", "%s: %s" %
                   (directory.name, exc.__class__.__name__))
    log_path = work / "retroarch.log"
    # A deck run records its pacing with a real driver; the control selects
    # null explicitly. A direct caller gets the deck default so the option
    # table is always complete and readable.
    audio_driver = audio_driver or DECK_DEFAULT_AUDIO_DRIVER

    def quoted(key: str, value: Any) -> str:
        text = str(value)
        if any(ord(char) < 0x20 or char in ('"', "\\") for char in text):
            refuse("config-invalid",
                   "%s contains an unsupported character" % key)
        return '%s = "%s"' % (key, text)

    for name, driver in (("video_driver", video_driver),
                         ("input_driver", input_driver),
                         ("audio_driver", audio_driver)):
        if driver is not None and DRIVER_RE.match(driver) is None:
            refuse("driver-invalid", "%s is not a plain driver name" % name)
    lines = [
        quoted("log_to_file", "true"),
        quoted("log_path", log_path),
        quoted("log_verbosity", "true"),
        quoted("network_cmd_enable", "true"),
        quoted("network_cmd_port", command_port),
        quoted("network_remote_enable", "true"),
        quoted("network_remote_base_port", remote_port),
        quoted("config_save_on_exit", "false"),
        quoted("core_options_path", work / "core-options.cfg"),
        # global_core_options=true removes the per-core option file from the
        # resolution path, so the file named by core_options_path is the single
        # authoritative source for gamebloke_hle and gamebloke_qualification.
        quoted("global_core_options", "true"),
        quoted("rgui_config_directory", work / "config"),
        quoted("playlist_directory", work / "playlists"),
        quoted("content_history_path",
               work / "playlists" / "content_history.lpl"),
        quoted("content_favorites_path",
               work / "playlists" / "content_favorites.lpl"),
        quoted("content_image_history_path",
               work / "playlists" / "content_image_history.lpl"),
        quoted("content_music_history_path",
               work / "playlists" / "content_music_history.lpl"),
        quoted("content_video_history_path",
               work / "playlists" / "content_video_history.lpl"),
        quoted("audio_mute", "false"),
    ]
    # Every performance-relevant option is written exactly once from the pinned
    # table; audio_driver is part of that table, so there is no separate append.
    for key, value in performance_options(audio_driver).items():
        lines.append(quoted(key, value))
    if video_driver is not None:
        lines.append(quoted("video_driver", video_driver))
    if input_driver is not None:
        lines.append(quoted("input_driver", input_driver))
    for key in sorted(directories):
        lines.append(quoted(key, directories[key]))
    config = work / "retroarch.cfg"
    atomic_write_bytes(config, ("\n".join(lines) + "\n").encode("utf-8"))
    return config


def write_core_options(path: Path, qualification: str) -> None:
    """Write the core-options file named by core_options_path.

    The main config no longer carries gamebloke_hle: the core-options file is
    the single authoritative source, so the HLE profile and the qualification
    workload are delivered together and read back from the core's echo.
    """
    if qualification not in QUALIFICATION_VALUES:
        refuse("config-invalid",
               "qualification is not off or canonical-v1")
    lines = [
        'gamebloke_hle = "%s"' % EXPECTED_PROFILE,
        'gamebloke_qualification = "%s"' % qualification,
    ]
    atomic_write_bytes(path, ("\n".join(lines) + "\n").encode("utf-8"))


def startup_log_tail(path: Path, limit: int = 8) -> str:
    """The last few non-empty startup lines, joined for a refusal detail.

    The read is bounded by ``LOG_LIMIT`` like every other log read, so a
    runaway startup log cannot turn a refusal detail into an unbounded read.
    """
    try:
        lines = read_text_bounded(path, LOG_LIMIT, "log").splitlines()
    except (KitError, OSError):
        return "no startup output"
    tail = [line.strip() for line in lines if line.strip()][-limit:]
    return " | ".join(tail)[:800] if tail else "no startup output"


def connect_command(deadline: float, command_port: int,
                    process: Optional[subprocess.Popen] = None,
                    startup_log: Optional[Path] = None,
                    file_log: Optional[Path] = None) -> socket.socket:
    """Prove the network command interface is ready.

    RetroArch services this interface over UDP: a TCP connection never
    succeeds, and a UDP send alone proves nothing because delivery is
    fire-and-forget. Readiness is therefore a bounded VERSION request that
    must receive a reply from the same socket. A process that exits before
    answering is reported separately: an early exit is a frontend failure,
    not a network timeout.
    """
    def exited() -> None:
        code = process.poll() if process is not None else None
        if code is None:
            return
        detail = "retroarch exited with status %s" % code
        if startup_log is not None:
            detail += "; stdout: " + startup_log_tail(startup_log)
        if file_log is not None:
            detail += "; log %s: %s" % (file_log.name,
                                        startup_log_tail(file_log))
        refuse("retroarch-exited-early", detail)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(0.25)
        while time.monotonic() < deadline:
            exited()
            try:
                sock.sendto(b"VERSION", ("127.0.0.1", command_port))
                sock.recvfrom(2048)
                return sock
            except OSError:
                time.sleep(0.05)
        exited()
    except OSError:
        pass
    sock.close()
    refuse("command-interface-unreachable",
           "127.0.0.1:%d did not answer a VERSION request" % command_port)


def probe_get_status(connection: socket.socket, command_port: int,
                     fixture_path: Path, deadline: float) -> None:
    """Prove the frontend loaded this core and this content.

    RetroArch's GET_STATUS reply is ``GET_STATUS PLAYING <system_id>,
    <basename>,crc32=<hex>``. A PAUSED reply, a different system id, a
    different basename or a different crc32 means the telemetry that follows
    cannot be trusted, so the run refuses with ``status-mismatch``. A
    CONTENTLESS or malformed reply is retried until the deadline, because the
    content may still be initializing.
    """
    fixture_bytes = read_bytes_bounded(fixture_path, FIXTURE_LIMIT, "fixture")
    expected_crc = zlib.crc32(fixture_bytes) & 0xffffffff
    expected_basename = fixture_path.name
    last = "no reply"
    while time.monotonic() < deadline:
        try:
            connection.sendto(b"GET_STATUS", ("127.0.0.1", command_port))
            reply, _addr = connection.recvfrom(4096)
        except OSError:
            last = "no reply"
            time.sleep(0.05)
            continue
        text = reply.decode("utf-8", "replace").strip()
        match = GET_STATUS_RE.match(text)
        if match is None:
            last = "malformed reply"
            time.sleep(0.05)
            continue
        status, system_id, basename, crc = match.groups()
        if status != "PLAYING":
            refuse("status-mismatch", "the frontend reports %s" % status)
        if system_id != "game_boy_advance":
            refuse("status-mismatch", "the system id is %r" % system_id)
        if basename != expected_basename:
            refuse("status-mismatch",
                   "the content basename is %r" % basename)
        if int(crc, 16) != expected_crc:
            refuse("status-mismatch",
                   "the content crc32 is %s" % crc)
        return
    refuse("status-mismatch",
           "GET_STATUS did not prove the content: %s" % last)


def stop_active_process(grace: float = 10.0) -> None:
    """Stop the frontend's whole process group, waiting for its unload.

    A frontend that ignores QUIT still unloads the core on SIGTERM and writes
    the session line; the kit owns this process group, so stopping it is safe.
    The group stop also reaps any helper the frontend spawned, even when the
    leader has already exited: the captured pgid remains valid while a member
    is alive.
    """
    global _ACTIVE_PROCESS, _ACTIVE_PGID
    process = _ACTIVE_PROCESS
    if process is None:
        return
    pgid = _ACTIVE_PGID if _ACTIVE_PGID is not None else process.pid
    try:
        os.killpg(pgid, signal.SIGTERM)
    except OSError:
        pass
    try:
        process.wait(timeout=grace)
    except (OSError, subprocess.TimeoutExpired):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except OSError:
            pass
        try:
            process.wait(timeout=5.0)
        except (OSError, subprocess.TimeoutExpired):
            pass
    _ACTIVE_PROCESS = None
    _ACTIVE_PGID = None


def send_remote_pad(remote_port: int) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for _name, joypad_id in RETRO_PAD_ORDER:
            # RetroArch's remote_message is {int port, device, index, id;
            # uint16_t state} = 20 bytes on the wire; the button state is
            # latched, so every press needs its matching release.
            packet = struct.pack("<iiiiH2x", 0, RETRO_DEVICE_JOYPAD, 0,
                                 joypad_id, 1)
            sock.sendto(packet, ("127.0.0.1", remote_port))
            time.sleep(0.02)
            packet = struct.pack("<iiiiH2x", 0, RETRO_DEVICE_JOYPAD, 0,
                                 joypad_id, 0)
            sock.sendto(packet, ("127.0.0.1", remote_port))
            time.sleep(0.02)
    finally:
        sock.close()


def wait_for_window(startup_log: Optional[Path], file_log: Optional[Path],
                    frames: int, deadline: float,
                    process: Optional[subprocess.Popen] = None,
                    refusal_code: str = "frame-target-unreached") -> None:
    total = 0
    while time.monotonic() < deadline:
        text, _source = telemetry_stream(startup_log, file_log)
        total = 0
        for line in find_telemetry_lines(text):
            try:
                parsed = parse_telemetry_line(line)
            except KitError:
                continue
            if parsed["kind"] == "window":
                total += parsed["frames"]
            elif parsed["kind"] == "session":
                # A session line closes the run: the core wrote it while
                # unloading, so no further window can arrive. The caller's
                # session check owns whether the frame target was reached.
                return
        if total >= frames:
            return
        if process is not None and process.poll() is not None:
            # The frontend exited without reaching the target; waiting out the
            # whole time bound would only delay the refusal.
            break
        time.sleep(0.05)
    refuse(refusal_code,
           "the telemetry recorded %d of %d frames before the deadline" %
           (total, frames))


def synthesize_session(startup_log: Optional[Path],
                       file_log: Optional[Path]) -> str:
    """Build a session line from window telemetry when the core never unloads.

    Control runs only. An offscreen frontend may never process QUIT, so the
    core never writes its own session line. The window lines carry the same
    primitives, and summing them keeps the observation honest; the control
    block records `session_source: windows`.
    """
    frames = wall_ns = cycles = offered = accepted = shortfall = dropped = 0
    last_tokens: Optional[Dict[str, str]] = None
    text, _source = telemetry_stream(startup_log, file_log)
    for line in find_telemetry_lines(text):
        try:
            parsed = parse_telemetry_line(line)
        except KitError:
            continue
        if parsed["kind"] != "window":
            continue
        tokens = {}
        for token in line[len(TELEMETRY_PREFIX):].split():
            key, value = token.split("=", 1)
            tokens[key] = value
        last_tokens = tokens
        frames += parsed["frames"]
        cycles += parsed["window_cycles"]
        wall_ns += parsed["wall_ns"]
        offered += int(tokens["audio_offered"])
        accepted += int(tokens["audio_accepted"])
        shortfall += int(tokens["audio_shortfall"])
        dropped += int(tokens["audio_dropped"])
    if last_tokens is None or frames < 1 or wall_ns < 1:
        refuse(UNMEASURED_MISSING_SESSION,
               "no session line and no window telemetry to summarize")
    fps_milli = frames * 1000000 // max(1, wall_ns // 1000000)
    values = {
        "schema": "2",
        "kind": "session",
        "session_frames": str(frames),
        "session_wall_ns": str(wall_ns),
        "run_mean_ns": last_tokens["run_mean_ns"],
        "fps_milli": str(fps_milli),
        "input_timeline_sha256": "null",
        "qualification": "off",
        "build_id": "null",
        "rom_sha256": "null",
        "hle_mask": "null",
        "run_nonce": "null",
        "guest_cycles": "null",
        "guest_instructions": "null",
        "semantic_digest": "null",
        "audio_sink": last_tokens["audio_sink"],
        "audio_offered": str(offered),
        "audio_accepted": str(accepted),
        "audio_shortfall": str(shortfall),
        "audio_dropped": str(dropped),
        "audio_status": last_tokens["audio_status"],
        "audio_underrun_likely": last_tokens["audio_underrun_likely"],
        "audio_occupancy_min": last_tokens["audio_occupancy_min"],
    }
    return TELEMETRY_PREFIX + " " + " ".join(
        "%s=%s" % (key, values[key]) for key in SESSION_KEYS)


def wait_for_session(startup_log: Optional[Path],
                     file_log: Optional[Path], deadline: float,
                     process: Optional[subprocess.Popen] = None) -> str:
    while time.monotonic() < deadline:
        text, _source = telemetry_stream(startup_log, file_log)
        sessions = [line for line in find_telemetry_lines(text)
                    if "kind=session" in line.split()]
        if len(sessions) > 1:
            refuse("session-line-multiple", "more than one kind=session line")
        if sessions:
            return text
        if process is not None and process.poll() is not None:
            # The core writes its session line while unloading, so an exited
            # frontend with no session line will never produce one.
            refuse(UNMEASURED_MISSING_SESSION,
                   "the frontend exited without a kind=session line")
        time.sleep(0.05)
    refuse(UNMEASURED_MISSING_SESSION, "no kind=session telemetry line")


def deck_command(args: argparse.Namespace) -> int:
    global _ACTIVE_PROCESS, _ACTIVE_PGID
    work = Path(args.work)
    ensure_work_dir(work)
    run_nonce = write_run_nonce(work)
    control = bool(getattr(args, "control", False))
    observation_only = bool(getattr(args, "observation_only", False))
    video_driver = getattr(args, "video_driver", None)
    input_driver = getattr(args, "input_driver", None)
    audio_driver = getattr(args, "audio_driver", None)
    if control:
        # The offscreen control selects its drivers explicitly: the default
        # input driver can fail to initialize without a session, and a missing
        # audio driver exits the process.
        input_driver = input_driver or "udev"
        audio_driver = audio_driver or "null"
    else:
        audio_driver = audio_driver or DECK_DEFAULT_AUDIO_DRIVER
    if control:
        mode = "deck-control"
    elif observation_only:
        mode = "deck-observation"
    else:
        mode = "deck"
    state: Dict[str, Any] = {
        "schema": "gamebloke.deck-kit/1",
        "mode": mode,
        "result": "incomplete",
        "step": "start",
        "time_bound_s": args.time_bound,
        "run_nonce": run_nonce,
    }
    if control:
        state["video_driver"] = video_driver
        state["input_driver"] = input_driver
        state["audio_driver"] = audio_driver
    partial_path = work / "deck.json"
    total = 10

    def write_partial(step: str) -> None:
        state["step"] = step
        try:
            atomic_write_json(partial_path, state)
        except KitError:
            refuse("work-unwritable", "the work directory is not writable")

    def handler(signum: int, _frame: Any) -> None:
        state["result"] = "incomplete"
        state["reason"] = "interrupted"
        try:
            atomic_write_json(partial_path, state)
        except KitError:
            pass
        if _ACTIVE_PROCESS is not None:
            pgid = (_ACTIVE_PGID if _ACTIVE_PGID is not None
                    else _ACTIVE_PROCESS.pid)
            try:
                os.killpg(pgid, signal.SIGTERM)
            except OSError:
                pass
        emit_summary(mode, state)
        raise SystemExit(128 + signum)

    previous = {}
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            previous[signum] = signal.signal(signum, handler)
        except (ValueError, OSError):
            pass
    try:
        if control and not video_driver:
            refuse("control-driver-missing",
                   "--control requires an explicit --video-driver")
        if control and observation_only:
            refuse("arguments-invalid",
                   "--observation-only cannot be combined with --control")
        if video_driver and not control:
            refuse("control-flag-required",
                   "--video-driver is only valid with --control")
        if input_driver and not control:
            refuse("control-flag-required",
                   "--input-driver is only valid with --control")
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
        core_version = core_library_version(core)
        state["core_version"] = core_version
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
        if not control and args.time_bound < DECK_DEFAULT_TIME_BOUND:
            refuse("time-bound-invalid",
                   "the time bound must be at least %d seconds for a result "
                   "run" % DECK_DEFAULT_TIME_BOUND)
        state["profile"] = EXPECTED_PROFILE
        state["hle_services"] = ",".join(EXPECTED_HLE_SERVICES)
        state["schedule"] = EXPECTED_SCHEDULE
        state["frames"] = args.frames
        state["time_bound_s"] = args.time_bound
        write_partial("validate-binding")

        progress(5, total, "write config")
        if not is_loopback_available():
            refuse("loopback-unavailable", "no loopback interface is present")
        command_port, remote_port = distinct_udp_ports()
        config = write_retroarch_config(work, video_driver, input_driver,
                                        audio_driver, command_port,
                                        remote_port)
        write_core_options(work / "core-options.cfg", "canonical-v1")
        readback = read_pacing_options(config, audio_driver)
        pacing = classify_pacing(readback)
        if pacing != "uncapped" and not observation_only:
            refuse("unmeasured-pacing",
                   "the read-back options are %s, not uncapped" % pacing)
        pacing_digest = pacing_options_digest(readback)
        log_path = work / "retroarch.log"
        state["command_port"] = command_port
        state["remote_port"] = remote_port
        write_partial("write-config")

        progress(6, total, "launch retroarch")
        retroarch = Path(args.retroarch)
        lstat_regular(retroarch, "retroarch")
        check_private(retroarch, "retroarch")
        startup_log = work / "retroarch.stdout.log"
        file_log = log_path
        state["startup_log"] = str(startup_log)
        state["retroarch_log"] = str(file_log)
        # The host condition is sampled before launch, and the kit CPU/wall
        # clock starts here so the ratio spans the measured run.
        host = host_record()
        kit_cpu_start = resource.getrusage(resource.RUSAGE_SELF)
        kit_wall_start = time.monotonic()
        # A reused log would let a previous run's session line be read as this
        # run's result. Both streams are removed before the launch.
        for stale in (startup_log, file_log):
            try:
                stale.unlink()
            except FileNotFoundError:
                pass
            except OSError as exc:
                refuse("work-unwritable",
                       "%s: %s" % (stale.name, exc.__class__.__name__))
        try:
            with open(startup_log, "wb") as output:
                _ACTIVE_PROCESS = subprocess.Popen(
                    [str(retroarch), "--config", str(config),
                     "--log-file=" + str(log_path),
                     "--max-frames=%d" % args.frames,
                     "-L", str(core), str(fixture)],
                    stdout=output, stderr=subprocess.STDOUT,
                    start_new_session=True,
                    env=dict(os.environ, GAMEBLOKE_RUN_NONCE=run_nonce))
                _ACTIVE_PGID = _ACTIVE_PROCESS.pid
        except OSError as exc:
            refuse("retroarch-launch-failed", exc.__class__.__name__)
        write_partial("launch-retroarch")

        progress(7, total, "connect command interface")
        deadline = time.monotonic() + min(5.0, max(1.0, args.time_bound))
        connection = connect_command(deadline, command_port, _ACTIVE_PROCESS,
                                     startup_log, file_log)
        status_deadline = time.monotonic() + min(10.0,
                                                 max(1.0, args.time_bound))
        probe_get_status(connection, command_port, fixture, status_deadline)
        write_partial("connect-command-interface")

        progress(8, total, "send input")
        send_remote_pad(remote_port)
        write_partial("send-input")

        progress(9, total, "collect telemetry")
        collect_deadline = time.monotonic() + max(1.0, args.time_bound)
        wait_for_window(
            startup_log, file_log, args.frames, collect_deadline,
            process=_ACTIVE_PROCESS,
            refusal_code=("frame-target-unreached" if control
                          else UNMEASURED_SHORT_SESSION))
        try:
            # UDP is fire-and-forget; send QUIT more than once.
            for _attempt in range(3):
                connection.sendto(b"QUIT", ("127.0.0.1", command_port))
                time.sleep(0.2)
        except OSError:
            pass
        finally:
            try:
                connection.close()
            except OSError:
                pass
        # The core writes its session line while unloading. Wait for the
        # frontend to exit (bounded) before reading, so a slow unload is not
        # mistaken for a missing session.
        if _ACTIVE_PROCESS is not None:
            try:
                _ACTIVE_PROCESS.wait(
                    timeout=min(30.0, max(5.0, float(args.time_bound))))
            except subprocess.TimeoutExpired:
                pass
        session_deadline = time.monotonic() + min(10.0,
                                                  max(1.0, args.time_bound))
        session_source = "core"
        try:
            text = wait_for_session(startup_log, file_log, session_deadline,
                                    process=_ACTIVE_PROCESS)
        except KitError as exc:
            if exc.code != UNMEASURED_MISSING_SESSION:
                raise
            # The frontend may ignore QUIT. Stop the process the kit launched;
            # it unloads the core and writes the session line on the way out.
            stopped = _ACTIVE_PROCESS
            stop_active_process()
            try:
                text = wait_for_session(startup_log, file_log,
                                        time.monotonic() + 10.0,
                                        process=stopped)
            except KitError as second:
                if second.code != UNMEASURED_MISSING_SESSION:
                    raise
                if not control:
                    raise
                stream_text, _stream_source = telemetry_stream(startup_log,
                                                               file_log)
                text = (stream_text + "\n" +
                        synthesize_session(startup_log, file_log) + "\n")
                session_source = "windows"
        session = single_session_line(text)
        if session["frames"] < args.frames or \
                session["frames"] < DECK_MIN_FRAMES:
            # The control wait keeps its own code; a qualification run that
            # did not reach the declared workload is unmeasured.
            refuse("frame-target-unreached" if control
                   else UNMEASURED_SHORT_SESSION,
                   "the session recorded %d frames, below the %d-frame target" %
                   (session["frames"], args.frames))
        windows = window_lines(text)
        if args.frames >= MEASURED_MIN_FRAMES:
            window = measured_window(windows)
        elif args.frames == COMPARABILITY_FRAMES:
            window = comparability_window(windows)
        else:
            refuse("frames-invalid",
                   "frames is not %d or at least %d" %
                   (COMPARABILITY_FRAMES, MEASURED_MIN_FRAMES))
        retroarch_version = log_retroarch_version(text)
        kit_cpu_end = resource.getrusage(resource.RUSAGE_SELF)
        kit_cpu_wall = (
            (kit_cpu_end.ru_utime + kit_cpu_end.ru_stime) -
            (kit_cpu_start.ru_utime + kit_cpu_start.ru_stime)) / max(
                1e-9, time.monotonic() - kit_wall_start)
        host["kit_cpu_wall"] = "%.3f" % kit_cpu_wall
        host["refresh_hz"] = refresh_hz(text)
        verdict = idle_verdict(host.get("_psi_raw"), host.get("_load_max_raw"),
                               kit_cpu_wall)
        if not control and not observation_only and verdict != "measured":
            # A contaminated host is unmeasured, never a verdict. The recorded
            # samples travel in the refusal so the refusal is auditable.
            refuse(UNMEASURED_HOST_CONTENDED,
                   "host not idle: psi=%s load_max=%s cpu_wall=%s" %
                   (host["psi_cpu_some_avg10"], host["load_norm_max"],
                    host["kit_cpu_wall"]))
        resolved_audio_driver = audio_driver or "unknown"
        if control:
            session_mode = "control"
        elif observation_only:
            session_mode = "observation"
        else:
            session_mode = "qualification"
        fields = session_fields(
            session, window, kit_sha256, core_sha256, core_version,
            fixture_sha256, retroarch_version, deck_model(), host,
            readback.get("audio_latency", "unavailable"), args.time_bound,
            session_mode, session_source, pacing, resolved_audio_driver,
            run_nonce)
        fields["run_nonce"] = run_nonce
        if not control:
            fields["pacing_options_sha256"] = pacing_digest
        if control:
            fields["video_driver"] = video_driver
            fields["input_driver"] = input_driver
            fields["audio_driver"] = resolved_audio_driver
        state.update(fields)
        write_partial("collect-telemetry")

        progress(10, total, "write result")
        state["result"] = "pass"
        state["step"] = "write-result"
        atomic_write_json(partial_path, state)
        emit_summary(mode, fields)
        return 0
    except KitError as exc:
        state["result"] = "refused"
        state["reason"] = exc.code
        try:
            atomic_write_json(partial_path, state)
        except KitError:
            pass
        print_refusal(exc)
        emit_summary(mode, state)
        return 2
    finally:
        stop_active_process(grace=5.0)
        for signum, prior in previous.items():
            try:
                signal.signal(signum, prior)
            except (ValueError, OSError):
                pass


# --- Rehearse ---------------------------------------------------------------


def package_digests(package: Path) -> Tuple[str, str, str]:
    lstat_directory(package, "package")
    allowed = PACKAGE_ALLOWED_NAMES
    try:
        present = {entry.name for entry in package.iterdir()}
    except OSError as exc:
        refuse("package-unreadable", exc.__class__.__name__)
    # Both package shapes verify: the Phase 72 shape is a subset of the
    # allowlist, and the Phase 75 shape adds the runner and the two bindings.
    if not present <= allowed:
        refuse("package-allowlist",
               "the package contains a file outside the allowlist")
    sums = read_sha256sums(package / "SHA256SUMS")
    if set(sums) != present - {"SHA256SUMS"}:
        refuse("package-allowlist", "SHA256SUMS does not cover the package")
    required = {"deck-qualification.py", "gamebloke_libretro.so",
                "rkanoid-fast-smoke.gba"}
    if not required <= set(sums):
        refuse("package-allowlist",
               "the package is missing a required kit, core, or fixture file")
    for name, digest in sums.items():
        # An allowlisted name that is a symlink to a file outside the package
        # would otherwise be read and hashed through the link.
        lstat_regular(package / name, "package-entry")
        actual = sha256_file(package / name)
        if actual != digest:
            refuse("package-digest-mismatch",
                   "%s differs from its SHA256SUMS entry" % name)
    return (sums["deck-qualification.py"], sums["gamebloke_libretro.so"],
            sums["rkanoid-fast-smoke.gba"])


def rehearse_command(args: argparse.Namespace) -> int:
    log = Path(args.log)
    check_private(log, "log")
    text = read_log_text(log)
    if args.package is not None:
        package = Path(args.package)
        check_private(package, "package")
        kit_sha, core_sha, fixture_sha = package_digests(package)
    else:
        kit_sha = core_sha = fixture_sha = "unknown"
    session = single_session_line(text)
    core_version = log_core_version(text)
    retroarch_version = log_retroarch_version(text)
    # A rehearsal does not launch, so it records the host probes without load
    # sampling: the load fields stay ``unavailable`` rather than fabricated.
    host = host_record(samples=[])
    host["refresh_hz"] = refresh_hz(text)
    fields = session_fields(
        session, None, kit_sha, core_sha, core_version, fixture_sha,
        retroarch_version, "unknown", host, "unknown", args.time_bound,
        "rehearsal", "log", "unknown", "unknown", None, result="rehearsal")
    if args.block is not None:
        block_path = Path(args.block)
        check_private(block_path, "block")
        lines = [SUMMARY_HEADER, "mode: rehearse"]
        for key in REHEARSAL_SUMMARY_FIELDS:
            value = fields[key]
            if key == "result":
                value = str(value).upper()
            if isinstance(value, bool):
                value = "true" if value else "false"
            lines.append("%s: %s" % (key, value))
        lines.append(SUMMARY_FOOTER)
        atomic_write_bytes(block_path,
                           ("\n".join(lines) + "\n").encode("utf-8"))
    emit_summary("rehearse", fields)
    return 0


# --- Result validation and verbatim record ----------------------------------

RESULT_BLOCK_LIMIT = 1024 * 1024
RECORD_LIMIT = 4 * 1024 * 1024
DECK_RESULT_HEADING = "## Deck result (verbatim)"
DECK_PARSED_HEADING = "### Parsed result"
# Keys that would turn the recorded result into a claim. The block has a fixed
# field set, so an extra key is already refused; these get a stable claim code.
BANNED_CLAIM_KEYS = frozenset((
    "threshold", "speed_verdict", "real_time", "real_time_claim",
    "audio_quality", "audio_quality_claim", "presentation",
    "presentation_claim", "compatibility", "compatibility_claim"))


def read_bytes_bounded(path: Path, limit: int, label: str) -> bytes:
    lstat_regular(path, label)
    if path.stat().st_size > limit:
        refuse(label + "-too-large", "%s exceeds %d bytes" % (label, limit))
    with open(path, "rb") as handle:
        return handle.read()


def decode_utf8(data: bytes, label: str) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        refuse(label + "-malformed", "%s is not UTF-8 text" % label)


def parse_result_int(value: str, label: str, low: int,
                     high: int = MAX_INTEGER) -> int:
    if re.fullmatch(r"[0-9]+", value) is None:
        refuse("result-malformed", "%s is not a decimal integer" % label)
    number = int(value, 10)
    if not low <= number <= high:
        refuse("result-malformed", "%s is outside %d..%d" %
               (label, low, high))
    return number


def parse_result_nullable_int(value: str, label: str, low: int,
                              high: int = MAX_INTEGER) -> Optional[int]:
    if value == "null":
        return None
    return parse_result_int(value, label, low, high)


def parse_block_fields(text: str) -> Dict[str, str]:
    """Parse the summary block shape and field order, without semantics."""
    lines = text.splitlines()
    if len(lines) < 3:
        refuse("result-block-malformed",
               "the block is shorter than its delimiters and mode line")
    if lines[0] != SUMMARY_HEADER:
        refuse("result-delimiter-mismatch",
               "the block does not start with the summary header")
    if lines[-1] != SUMMARY_FOOTER:
        refuse("result-delimiter-mismatch",
               "the block does not end with the summary footer")
    if lines[1] != "mode: deck":
        refuse("result-mode-mismatch",
               "the block does not declare mode: deck")
    fields: Dict[str, str] = {}
    order: List[str] = []
    for line in lines[2:-1]:
        if ": " not in line:
            refuse("result-field-malformed",
                   "a line is not in 'key: value' form")
        key, value = line.split(": ", 1)
        if key in BANNED_CLAIM_KEYS:
            refuse("result-claim-violated",
                   "%s is a claim the result record forbids" % key)
        if key in fields:
            refuse("result-field-duplicate", "%s appears twice" % key)
        fields[key] = value
        order.append(key)
    expected = list(DECK_SUMMARY_FIELDS)
    if order != expected:
        missing = [key for key in expected if key not in fields]
        extra = [key for key in order if key not in expected]
        if missing:
            refuse("result-field-missing", "missing field %s" % missing[0])
        if extra:
            refuse("result-field-unknown", "unknown field %s" % extra[0])
        refuse("result-field-order",
               "fields are not in DECK_SUMMARY_FIELDS order")
    return fields


def parse_result_values(fields: Dict[str, str]) -> Dict[str, Any]:
    """Apply every field's named-source rule and recompute the rates."""
    if fields["result"].upper() != "PASS":
        refuse("result-not-pass",
               "result is %r, not PASS" % fields["result"])
    if fields["fixture_id"] != PINNED_FIXTURE_ID:
        refuse("fixture-binding-invalid",
               "fixture_id is not %s" % PINNED_FIXTURE_ID)
    if fields["profile"] != EXPECTED_PROFILE:
        refuse("profile-binding-mismatch",
               "profile is not %s" % EXPECTED_PROFILE)
    if fields["hle_services"] != ",".join(EXPECTED_HLE_SERVICES):
        refuse("profile-binding-mismatch",
               "hle_services is not the embedded agb-hle list")
    if fields["schedule"] != EXPECTED_SCHEDULE:
        refuse("schedule-mismatch",
               "schedule is not %s" % EXPECTED_SCHEDULE)
    if not fields["core_version"].startswith(EXPECTED_CORE_VERSION):
        refuse("core-version-mismatch",
               "core_version does not start with %s" % EXPECTED_CORE_VERSION)
    for key in ("kit_sha256", "core_sha256", "fixture_sha256"):
        if not is_hex64(fields[key]):
            refuse("result-malformed",
                   "%s is not a lowercase SHA-256 digest" % key)
    if fields["fixture_sha256"] != PINNED_FIXTURE_SHA256:
        refuse("fixture-binding-invalid",
               "fixture_sha256 is not the pinned fixture digest")
    frames = parse_result_int(fields["frames"], "frames", DECK_MIN_FRAMES)
    wall_ns = parse_result_int(fields["wall_ns"], "wall_ns", 1)
    recorded_fps_milli = parse_result_int(
        fields["fps_milli"], "fps_milli", 0)
    fps_milli, guest_fps, realtime_ratio = derive_rates(frames, wall_ns)
    if recorded_fps_milli != fps_milli:
        refuse("result-rate-mismatch",
               "fps_milli disagrees with frames and wall_ns")
    if fields["guest_fps"] != guest_fps:
        refuse("result-rate-mismatch",
               "guest_fps disagrees with frames and wall_ns")
    if fields["realtime_ratio"] != realtime_ratio:
        refuse("result-rate-mismatch",
               "realtime_ratio disagrees with frames and wall_ns")
    if fields["input_timeline_sha256"] != EXPECTED_INPUT_TIMELINE_SHA256:
        refuse("result-timeline-mismatch",
               "input_timeline_sha256 is not the pinned digest")
    if fields["qualification"] != "canonical-v1":
        refuse("result-option-mismatch",
               "qualification is not canonical-v1")
    if fields["build_id"] != fields["core_version"]:
        refuse("build-id-mismatch",
               "build_id is not the recorded core_version")
    # Bind the block to the tracked manifest's source-only identity. The core's
    # ``library_version`` is compiler-specific, so compare the embedded source
    # revision rather than the whole value: a different revision refuses, while
    # a different compiler fingerprint suffix is accepted and recorded.
    manifest = manifest_values()
    if build_id_revision(fields["build_id"]) != \
            build_id_revision(manifest["build_id"]):
        refuse("build-id-mismatch",
               "the block build_id embeds a different source revision")
    if not is_hex64(fields["rom_sha256"]):
        refuse("result-malformed",
               "rom_sha256 is not a lowercase SHA-256 digest")
    if fields["rom_sha256"] != PINNED_FIXTURE_SHA256:
        refuse("rom-digest-mismatch",
               "rom_sha256 is not the pinned fixture digest")
    if fields["hle_mask"] != str(expected_hle_mask()):
        refuse("hle-mask-mismatch",
               "hle_mask is not the profile-derived mask")
    if not is_hex64(fields["semantic_digest"]):
        refuse("result-malformed",
               "semantic_digest is not a lowercase SHA-256 digest")
    if fields["session_source"] != "core":
        refuse("result-session-source",
               "session_source is not core")
    if fields["pacing"] != "uncapped":
        refuse("unmeasured-pacing",
               "pacing is %r, not uncapped" % fields["pacing"])
    if not fields["audio_driver"]:
        refuse("result-source-missing", "audio_driver is empty")
    if not is_hex64(fields["pacing_options_sha256"]):
        refuse("result-malformed",
               "pacing_options_sha256 is not a lowercase SHA-256 digest")
    if fields["pacing_options_sha256"] != pacing_options_digest(
            performance_options(fields["audio_driver"])):
        refuse("pacing-options-mismatch",
               "pacing_options_sha256 is not the digest of the recorded "
               "options")
    measured_frames = parse_result_int(
        fields["measured_frames"], "measured_frames", 0)
    measured_cycles = parse_result_int(
        fields["measured_cycles"], "measured_cycles", 0)
    measured_wall_ns = parse_result_int(
        fields["measured_wall_ns"], "measured_wall_ns", 1)
    guest_cycles = parse_result_int(fields["guest_cycles"], "guest_cycles", 0)
    guest_instructions = parse_result_int(
        fields["guest_instructions"], "guest_instructions", 1)
    if guest_cycles < measured_cycles:
        refuse("guest-work-inconsistent",
               "guest_cycles is below the measured cycle total")
    # Re-apply the generator's guest-work bounds: the counters are self-asserted
    # by the block, and the machine cannot retire more instructions than cycles
    # or execute outside the frame-derived cycle range.
    if not (frames - 1) * FRAME_CYCLES <= guest_cycles <= frames * FRAME_CYCLES:
        refuse("guest-work-inconsistent",
               "guest_cycles is outside the frame bound")
    if not 1 <= guest_instructions <= guest_cycles:
        refuse("guest-work-inconsistent",
               "guest_instructions is outside 1..guest_cycles")
    if not (measured_frames - 1) * FRAME_CYCLES <= measured_cycles \
            <= measured_frames * FRAME_CYCLES:
        refuse("result-rate-mismatch",
               "measured_cycles is outside the frame bound")
    recorded_verdict = fields["window_verdict"]
    ratio_text = "%.6f" % float(window_ratio(measured_cycles,
                                             measured_wall_ns))
    if recorded_verdict == "comparability":
        if measured_frames != COMPARABILITY_FRAMES:
            refuse("result-rate-mismatch",
                   "a comparability block must measure %d frames" %
                   COMPARABILITY_FRAMES)
        verdict = "comparability"
    else:
        if measured_frames < MEASURED_WINDOW_FRAMES:
            refuse("unmeasured-short-session",
                   "the measured block has %d frames, below %d" %
                   (measured_frames, MEASURED_WINDOW_FRAMES))
        verdict = "native" if is_native(measured_cycles, measured_wall_ns) \
            else "shortfall"
        if recorded_verdict != verdict:
            refuse("result-verdict-mismatch",
                   "window_verdict is %r, not the recomputed %r" %
                   (recorded_verdict, verdict))
    if fields["window_ratio"] != ratio_text:
        refuse("result-rate-mismatch",
               "window_ratio disagrees with the measured integers")
    if fields["decision_rule"] != DECISION_RULE:
        refuse("result-decision-rule",
               "decision_rule is not %s" % DECISION_RULE)
    if fields["workload_id"] != workload_identity_from_values(manifest):
        refuse("workload-id-mismatch",
               "workload_id is not the canonical manifest identity")
    status = fields["audio_status"]
    if status not in AUDIO_STATUSES:
        refuse("result-malformed",
               "audio_status is not available, inactive, or unavailable")
    underrun = parse_result_nullable_int(
        fields["audio_underrun_likely"], "audio_underrun_likely", 0)
    occupancy = parse_result_nullable_int(
        fields["audio_occupancy_min"], "audio_occupancy_min", 0, 100)
    if status == "available":
        if underrun is None or occupancy is None:
            refuse("audio-status-inconsistent",
                   "available audio must carry numeric underrun and "
                   "occupancy")
    elif underrun is not None or occupancy is not None:
        refuse("audio-status-inconsistent",
               "%s audio must carry null underrun and occupancy" % status)
    if fields["audio_sink"] not in ("batch", "single", "none"):
        refuse("result-malformed",
               "audio_sink is not batch, single, or none")
    audio_offered = parse_result_int(fields["audio_offered"], "audio_offered", 0)
    audio_accepted = parse_result_int(
        fields["audio_accepted"], "audio_accepted", 0)
    audio_shortfall = parse_result_int(
        fields["audio_shortfall"], "audio_shortfall", 0)
    audio_dropped = parse_result_int(
        fields["audio_dropped"], "audio_dropped", 0)
    if audio_accepted > audio_offered:
        refuse("result-malformed",
               "audio_accepted exceeds audio_offered")
    if audio_shortfall != audio_offered - audio_accepted:
        refuse("result-malformed",
               "audio_shortfall is not offered minus accepted")
    time_bound = parse_result_int(fields["time_bound_s"], "time_bound_s", 600)
    if NONCE_RE.match(fields["run_nonce"]) is None:
        refuse("result-malformed",
               "run_nonce is not 32 lowercase hex characters")
    audio_latency = parse_result_int(
        fields["audio_latency"], "audio_latency", 0)
    if audio_latency != dict(PERFORMANCE_OPTIONS)["audio_latency"]:
        refuse("result-malformed",
               "audio_latency is not the pinned 64")
    if fields["psi_cpu_some_avg10"] != "unavailable" and \
            PSI_RE.match(fields["psi_cpu_some_avg10"]) is None:
        refuse("result-malformed",
               "psi_cpu_some_avg10 is not unavailable or a two-decimal value")
    if fields["refresh_hz"] != "unavailable" and \
            DECIMAL_RE.match(fields["refresh_hz"]) is None:
        refuse("result-malformed",
               "refresh_hz is not unavailable or a decimal value")
    for key in ("load_norm_min", "load_norm_median", "load_norm_max",
                "load_norm_spread", "kit_cpu_wall"):
        if THREE_DECIMAL_RE.match(fields[key]) is None:
            refuse("result-malformed",
                   "%s is not a three-decimal value" % key)
    if fields["session_mode"] not in ("desktop", "gaming", "unknown"):
        refuse("result-malformed",
               "session_mode is not desktop, gaming, or unknown")
    if fields["power_source"] not in ("ac", "battery", "unknown"):
        refuse("result-malformed",
               "power_source is not ac, battery, or unknown")
    for key in ("retroarch_version", "deck_model", "host_os_id",
                "host_os_version", "kernel_release", "flatpak_ref",
                "flatpak_commit"):
        if not fields[key]:
            refuse("result-source-missing", "%s is empty" % key)
    return {
        "result": "PASS",
        "kit_sha256": fields["kit_sha256"],
        "core_sha256": fields["core_sha256"],
        "core_version": fields["core_version"],
        "fixture_id": fields["fixture_id"],
        "fixture_sha256": fields["fixture_sha256"],
        "profile": fields["profile"],
        "hle_services": fields["hle_services"],
        "schedule": fields["schedule"],
        "workload_id": fields["workload_id"],
        "frames": frames,
        "wall_ns": wall_ns,
        "fps_milli": fps_milli,
        "guest_fps": guest_fps,
        "realtime_ratio": realtime_ratio,
        "input_timeline_sha256": fields["input_timeline_sha256"],
        "qualification": fields["qualification"],
        "build_id": fields["build_id"],
        "rom_sha256": fields["rom_sha256"],
        "hle_mask": fields["hle_mask"],
        "guest_cycles": guest_cycles,
        "guest_instructions": guest_instructions,
        "semantic_digest": fields["semantic_digest"],
        "session_source": fields["session_source"],
        "pacing": fields["pacing"],
        "audio_driver": fields["audio_driver"],
        "audio_sink": fields["audio_sink"],
        "audio_offered": audio_offered,
        "audio_accepted": audio_accepted,
        "audio_shortfall": audio_shortfall,
        "audio_dropped": audio_dropped,
        "audio_latency": audio_latency,
        "measured_frames": measured_frames,
        "measured_cycles": measured_cycles,
        "measured_wall_ns": measured_wall_ns,
        "window_ratio": ratio_text,
        "window_verdict": verdict,
        "decision_rule": DECISION_RULE,
        "audio_status": status,
        "audio_underrun_likely": underrun,
        "audio_occupancy_min": occupancy,
        "retroarch_version": fields["retroarch_version"],
        "deck_model": fields["deck_model"],
        "host_os_id": fields["host_os_id"],
        "host_os_version": fields["host_os_version"],
        "kernel_release": fields["kernel_release"],
        "psi_cpu_some_avg10": fields["psi_cpu_some_avg10"],
        "load_norm_min": fields["load_norm_min"],
        "load_norm_median": fields["load_norm_median"],
        "load_norm_max": fields["load_norm_max"],
        "load_norm_spread": fields["load_norm_spread"],
        "kit_cpu_wall": fields["kit_cpu_wall"],
        "session_mode": fields["session_mode"],
        "power_source": fields["power_source"],
        "refresh_hz": fields["refresh_hz"],
        "flatpak_ref": fields["flatpak_ref"],
        "flatpak_commit": fields["flatpak_commit"],
        "time_bound_s": time_bound,
        "run_nonce": fields["run_nonce"],
        "pacing_options_sha256": fields["pacing_options_sha256"],
    }


def validate_result_block(text: str, package: Path) -> Dict[str, Any]:
    result = parse_result_values(parse_block_fields(text))
    scan_result_paths(text)
    kit_sha, core_sha, fixture_sha = package_digests(package)
    if result["kit_sha256"] != kit_sha:
        refuse("result-digest-mismatch",
               "kit_sha256 differs from the packaged script digest")
    if result["core_sha256"] != core_sha:
        refuse("result-digest-mismatch",
               "core_sha256 differs from the packaged core digest")
    if result["fixture_sha256"] != fixture_sha:
        refuse("result-digest-mismatch",
               "fixture_sha256 differs from the packaged fixture digest")
    if fixture_sha != PINNED_FIXTURE_SHA256:
        refuse("fixture-digest-mismatch",
               "the packaged fixture SHA-256 differs from the pinned digest")
    # ``parse_result_values`` binds the block's self-asserted ``build_id`` to the
    # tracked manifest's source revision. The packaged core is deliberately not
    # loaded here: the package may hold a foreign-architecture module (the
    # documented Mac-side validation of a Linux Deck package), and the core
    # bytes are already bound by ``package_digests``/SHA256SUMS. A host-class
    # mismatch therefore never turns into a ``core-version-unreadable`` refusal.
    return result


def validate_result_command(args: argparse.Namespace) -> int:
    block_path = resolve_cli_path(args.block)
    check_private(block_path, "block")
    block_text = decode_utf8(
        read_bytes_bounded(block_path, RESULT_BLOCK_LIMIT, "block"), "block")
    package = resolve_cli_path(args.package)
    check_private(package, "package")
    result = validate_result_block(block_text, package)
    print("result: valid window_verdict=%s window_ratio=%s "
          "measured_frames=%s guest_fps=%s realtime_ratio=%s "
          "audio_status=%s" %
          (result["window_verdict"], result["window_ratio"],
           result["measured_frames"], result["guest_fps"],
           result["realtime_ratio"], result["audio_status"]))
    return 0


def combine_command(args: argparse.Namespace) -> int:
    runs = []
    for run_text in args.run:
        path = resolve_cli_path(run_text)
        check_private(path, "run")
        block = decode_utf8(
            read_bytes_bounded(path, RESULT_BLOCK_LIMIT, "run"), "run")
        runs.append(parse_result_values(parse_block_fields(block)))
    if len(runs) != 3:
        refuse("runs-invalid", "combine needs exactly three --run blocks")
    combined = combine_runs(runs)
    cycles = sorted(run["measured_cycles"] for run in runs)
    walls = sorted(run["measured_wall_ns"] for run in runs)
    first = runs[0]
    fields = {
        "result": "PASS",
        "workload_id": first["workload_id"],
        "runs": len(runs),
        "decision_rule": DECISION_RULE,
        "verdict": combined["verdict"],
        "window_ratio_min": "%.6f" % float(combined["min"]),
        "window_ratio_median": "%.6f" % float(combined["median"]),
        "window_ratio_max": "%.6f" % float(combined["max"]),
        "measured_cycles_min": cycles[0],
        "measured_cycles_median": cycles[1],
        "measured_cycles_max": cycles[2],
        "measured_wall_ns_min": walls[0],
        "measured_wall_ns_median": walls[1],
        "measured_wall_ns_max": walls[2],
        "pacing": first["pacing"],
        "input_timeline_sha256": first["input_timeline_sha256"],
        "qualification": first["qualification"],
    }
    emit_summary("combine", fields)
    return 0


def compare_command(args: argparse.Namespace) -> int:
    """Compare returned run blocks and refuse different workload ids.

    Every block is parsed and recomputed against the canonical manifest, so a
    block whose recorded id was not derived from the tracked manifest refuses
    ``workload-id-mismatch`` before the cross-block set check.
    """
    if len(args.run) < 2:
        refuse("arguments-invalid", "compare needs at least two --run blocks")
    identities = set()
    for run_text in args.run:
        path = resolve_cli_path(run_text)
        check_private(path, "run")
        block = decode_utf8(
            read_bytes_bounded(path, RESULT_BLOCK_LIMIT, "run"), "run")
        values = parse_result_values(parse_block_fields(block))
        identities.add(values["workload_id"])
    if len(identities) != 1:
        refuse("workload-id-mismatch",
               "the runs do not share one workload_id")
    print("compared: workload_id=%s runs=%d" %
          (identities.pop(), len(args.run)))
    return 0


def locate_deck_result(text: str) -> Tuple[List[str], int, int]:
    lines = text.splitlines(keepends=True)
    heading = None
    for index, line in enumerate(lines):
        if line.rstrip("\r\n") == DECK_RESULT_HEADING:
            heading = index
            break
    if heading is None:
        refuse("record-section-missing",
               "the record has no %r section" % DECK_RESULT_HEADING)
    open_index = heading + 1
    while open_index < len(lines) and not lines[open_index].startswith("```"):
        open_index += 1
    if open_index >= len(lines):
        refuse("record-fence-missing",
               "the Deck result section has no fenced block")
    if lines[open_index].rstrip("\r\n") not in ("```text", "```"):
        refuse("record-fence-malformed",
               "the Deck result fence is not a text block")
    close_index = open_index + 1
    while close_index < len(lines) and \
            lines[close_index].rstrip("\r\n") != "```":
        close_index += 1
    if close_index >= len(lines):
        refuse("record-fence-unclosed",
               "the Deck result fence is not closed")
    return lines, open_index, close_index


def extract_deck_result(text: str) -> str:
    lines, open_index, close_index = locate_deck_result(text)
    return "".join(lines[open_index + 1:close_index])


def render_parsed_result(parsed: Dict[str, Any]) -> List[str]:
    payload = json.dumps(parsed, indent=2, sort_keys=True, allow_nan=False)
    return ["### Parsed result\n", "\n", "```json\n", payload + "\n", "```\n"]


def strip_parsed_result(lines: List[str], close_index: int) -> List[str]:
    index = close_index + 1
    while index < len(lines) and lines[index].strip() == "":
        index += 1
    if index >= len(lines) or \
            lines[index].rstrip("\r\n") != DECK_PARSED_HEADING:
        return lines
    # Only blank lines may separate the heading from its fenced block. Scanning
    # forward for any fence would bind to a later section's fence and delete
    # every tracked line in between.
    fence = index + 1
    while fence < len(lines) and lines[fence].strip() == "":
        fence += 1
    if fence >= len(lines) or \
            lines[fence].rstrip("\r\n") != "```json":
        refuse("record-parsed-malformed",
               "the parsed result heading is not followed by a json fence")
    end = fence + 1
    while end < len(lines):
        stripped = lines[end].strip()
        if stripped == "```":
            break
        # A heading before the closing fence means this json block is unclosed:
        # binding to a later section's fence would delete every line between.
        if stripped.startswith("#"):
            refuse("record-parsed-unclosed",
                   "the parsed result fence is not closed before the next "
                   "section")
        end += 1
    if end >= len(lines):
        refuse("record-parsed-unclosed",
               "the parsed result fence is not closed")
    end += 1
    return lines[:index] + lines[end:]


def replace_deck_result(text: str, block_text: str,
                        parsed: Dict[str, Any]) -> str:
    lines, open_index, close_index = locate_deck_result(text)
    existing = "".join(lines[open_index + 1:close_index])
    if existing and existing != block_text:
        refuse("record-conflict",
               "the record already holds a different Deck result block")
    lines = strip_parsed_result(lines, close_index)
    new_lines = lines[:open_index + 1] + [block_text] + lines[close_index:]
    close_after = open_index + 2
    new_lines = (new_lines[:close_after + 1] + ["\n"] +
                 render_parsed_result(parsed) +
                 new_lines[close_after + 1:])
    return "".join(new_lines)


def record_result_command(args: argparse.Namespace) -> int:
    block_path = resolve_cli_path(args.block)
    record_path = resolve_cli_path(args.record)
    package = resolve_cli_path(args.package)
    check_private(block_path, "block")
    check_private(record_path, "record")
    check_private(package, "package")
    block_bytes = read_bytes_bounded(block_path, RESULT_BLOCK_LIMIT, "block")
    block_text = decode_utf8(block_bytes, "block")
    if not block_text.endswith("\n"):
        refuse("result-block-malformed",
               "the block must end with a newline so its fence stays intact")
    # A claim key must never reach the tracked record, even in a line the
    # shape parser would otherwise ignore.
    for line in block_text.splitlines():
        if ": " in line:
            key = line.split(": ", 1)[0]
            if key in BANNED_CLAIM_KEYS:
                refuse("result-claim-violated",
                       "%s is a claim the result record forbids" % key)
    # A path-like token must never reach the tracked record, even if the block
    # is otherwise well formed.
    scan_result_paths(block_text)
    # The record writer runs the same validation as validate-result: field
    # semantics, path scan, package digests, and the pinned fixture digest.
    parsed: Dict[str, Any] = validate_result_block(block_text, package)
    parsed["status"] = "accepted"
    record_bytes = read_bytes_bounded(record_path, RECORD_LIMIT, "record")
    record_text = decode_utf8(record_bytes, "record")
    updated = replace_deck_result(record_text, block_text, parsed)
    atomic_write_bytes(record_path, updated.encode("utf-8"))
    written = decode_utf8(
        read_bytes_bounded(record_path, RECORD_LIMIT, "record"), "record")
    if extract_deck_result(written) != block_text:
        refuse("record-write-mismatch",
               "the written block does not byte-match the input block")
    print("recorded: %s status=%s" %
          (record_path.name, parsed.get("status", "unknown")))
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

    headless = sub.add_parser(
        "headless", help="measure headless real-time headroom")
    headless.add_argument("--runner", required=True)
    headless.add_argument("--build-dir", default=None)
    headless.add_argument("--build-binding", default=None)
    headless.add_argument("--fixture", required=True)
    headless.add_argument("--profile", default=None)
    headless.add_argument("--profile-binding", default=None)
    headless.add_argument("--frames", type=int,
                          default=HEADLESS_DEFAULT_FRAMES)
    headless.add_argument("--measure-after-frames", type=int, default=0)
    headless.add_argument("--runs", type=int, default=HEADLESS_DEFAULT_RUNS)
    headless.add_argument("--work", required=True)
    headless.add_argument("--output", required=True)
    headless.add_argument("--time-bound", type=int,
                          default=HEADLESS_DEFAULT_TIME_BOUND)

    validate = sub.add_parser(
        "validate-headroom",
        help="validate one headless headroom receipt")
    validate.add_argument("--receipt", required=True)

    verify_recipe_parser = sub.add_parser(
        "verify-recipe",
        help="validate the tracked build recipe against the checkout")
    verify_recipe_parser.add_argument("--recipe", required=True)
    verify_recipe_parser.add_argument("--source-root", required=True)
    verify_recipe_parser.add_argument("--manifest", default=None)

    validate_result = sub.add_parser(
        "validate-result",
        help="validate one returned Deck summary block against the package")
    validate_result.add_argument("--block", required=True)
    validate_result.add_argument("--package", required=True)

    record_result = sub.add_parser(
        "record-result",
        help="record one returned Deck summary block verbatim")
    record_result.add_argument("--block", required=True)
    record_result.add_argument("--record", required=True)
    record_result.add_argument("--package", required=True)

    combine = sub.add_parser(
        "combine",
        help="combine exactly three returned Deck run blocks")
    combine.add_argument("--run", action="append", required=True)

    compare = sub.add_parser(
        "compare",
        help="compare returned Deck run blocks by workload_id")
    compare.add_argument("--run", action="append", required=True)

    package = sub.add_parser(
        "package", help="copy the Deck package allowlist and SHA256SUMS")
    package.add_argument("--core", required=True)
    package.add_argument("--fixture", required=True)
    package.add_argument("--out", required=True)
    package.add_argument("--runner", default=None,
                         help="the static gamebloke-run to package")
    package.add_argument("--manifest", default=None,
                         help="the workload manifest to package")
    package.add_argument("--profile", default=None,
                         help="the tracked profile to copy and bind")
    package.add_argument("--build-binding", default=None,
                         help="the container-written build binding to package")

    deck = sub.add_parser("deck", help="run the Deck session")
    deck.add_argument("--core", required=True)
    deck.add_argument("--expect-core-sha256", required=True)
    deck.add_argument("--fixture", required=True)
    deck.add_argument("--work", required=True)
    deck.add_argument("--retroarch", default="/app/bin/retroarch")
    deck.add_argument("--frames", type=int, default=DECK_DEFAULT_FRAMES)
    deck.add_argument("--time-bound", type=int,
                      default=DECK_DEFAULT_TIME_BOUND)
    deck.add_argument("--control", action="store_true",
                      help="startup control run; never a finish-line result")
    deck.add_argument("--observation-only", action="store_true",
                      help="record audio evidence for a vsync- or audio-paced "
                           "run; never emits a verdict")
    deck.add_argument("--video-driver", default=None,
                      help="video driver for a --control run")
    deck.add_argument("--input-driver", default=None,
                      help="input driver for a --control run (default udev)")
    deck.add_argument("--audio-driver", default=None,
                      help="audio driver (default pulse for a deck run, null "
                           "for --control)")

    rehearse = sub.add_parser(
        "rehearse", help="parse a canned telemetry log without launching")
    rehearse.add_argument("--log", required=True)
    rehearse.add_argument("--package", default=None)
    rehearse.add_argument("--block", default=None)
    rehearse.add_argument("--time-bound", type=int,
                          default=DECK_DEFAULT_TIME_BOUND)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "self-check":
            return self_check_command(args)
        if args.command == "headless":
            return headless_command(args)
        if args.command == "validate-headroom":
            return validate_headroom_command(args)
        if args.command == "verify-recipe":
            return verify_recipe_command(args)
        if args.command == "validate-result":
            return validate_result_command(args)
        if args.command == "record-result":
            return record_result_command(args)
        if args.command == "combine":
            return combine_command(args)
        if args.command == "compare":
            return compare_command(args)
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
