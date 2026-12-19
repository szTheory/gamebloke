#!/usr/bin/env python3
"""Phase 71 deterministic instruction-count gate for the bundled fixture.

Subcommand ``check`` runs the pinned rkanoid fixture for the documented
20-frame window, parses ``time.instructions`` from the runner's bounded result,
adds an optional test-only instruction seed, and refuses when the effective
total is above the documented absolute ceiling. Wall time is measured and
printed but it is never part of the verdict.

Gate constants, derived from the Phase 70 completion revision
``75e3d7562f4851f3cbe67bbfb0f8a4387b460f28``:

* pinned fixture: ``rkanoid-fast-smoke`` with SHA-256
  ``b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48``;
* pinned frame count: 20 (the per-frame average is window-dependent because the
  first frames carry boot/init work, so the window is pinned and the total is
  compared);
* pinned cycle budget: 5,617,920 (20 * 280,896 cycles per frame);
* measured total at the pinned revision: 625,567 instructions;
* margin: 2 percent, so a host compiler that is neutral-to-slightly-different
  does not fail the gate;
* ceiling: 625,567 * (100 + 2) // 100 = 638,078 instructions.

The failure code is the stable ``instruction-ceiling-exceeded``.
"""

from __future__ import annotations

import argparse
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import BenchError, strict_json_bytes  # noqa: E402
from phase70_proof import Phase70Error, parse_decimal as _checked_decimal  # noqa: E402

PHASE70_COMPLETION_REVISION = "75e3d7562f4851f3cbe67bbfb0f8a4387b460f28"
PINNED_FIXTURE_SHA256 = (
    "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48")
PINNED_FRAMES = 20
PINNED_BUDGET_CYCLES = 5_617_920
MEASURED_20_FRAMES = 625_567
MARGIN_PERCENT = 2
CEILING_20_FRAMES = MEASURED_20_FRAMES * (100 + MARGIN_PERCENT) // 100
RESULT_LIMIT = 4 * 1024 * 1024
PROCESS_TIMEOUT = 120.0
MAX_SEED_INSTRUCTIONS = 10_000_000
CEILING_REASON = "instruction-ceiling-exceeded"


class Phase71Error(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise Phase71Error(code, detail)


def parse_decimal(value: Any, label: str) -> int:
    """Parse an integer string with the checked Phase 70 parser."""
    try:
        return _checked_decimal(value, label)
    except Phase70Error as exc:
        refuse(exc.code, exc.detail)


def require_regular(path: Path, label: str) -> None:
    """Require a regular, non-symlink file (never a directory or a link)."""
    try:
        info = path.lstat()
    except OSError as exc:
        refuse("missing-file", "%s: %s" % (label, exc.__class__.__name__))
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        refuse("unsafe-file", "%s must be a regular non-symlink file" % label)


def derive_ceiling(measured: int, margin_percent: int) -> int:
    """Return the absolute ceiling for a measured total and a stated margin."""
    if isinstance(measured, bool) or not isinstance(measured, int) or measured <= 0:
        refuse("ceiling-invalid", "measured total must be a positive integer")
    if isinstance(margin_percent, bool) or \
            not isinstance(margin_percent, int) or not 0 <= margin_percent <= 100:
        refuse("ceiling-invalid",
               "margin percent must be an integer in 0..100")
    return measured * (100 + margin_percent) // 100


def validate_frames(frames: int) -> int:
    """The documented ceiling applies only to the pinned frame window."""
    if isinstance(frames, bool) or not isinstance(frames, int):
        refuse("frame-count-mismatch", "frame count must be an integer")
    if frames != PINNED_FRAMES:
        refuse("frame-count-mismatch",
               "the ceiling is documented for the pinned %d-frame window, not %d"
               % (PINNED_FRAMES, frames))
    return frames


def ceiling_verdict(effective_instructions: int) -> Optional[str]:
    """Return the refusal reason above the ceiling, or None below it.

    The verdict deliberately takes only the instruction total. Wall time is not
    an argument, so it can never change the verdict.
    """
    if isinstance(effective_instructions, bool) or \
            not isinstance(effective_instructions, int) or \
            effective_instructions < 0:
        refuse("sample-malformed",
               "effective instruction total must be a non-negative integer")
    if effective_instructions > CEILING_20_FRAMES:
        return CEILING_REASON
    return None


def get_object(node: Any, label: str) -> dict:
    if not isinstance(node, dict):
        refuse("sample-malformed", "%s is not an object" % label)
    return node


def extract_instructions(document: Any) -> int:
    """Validate one bounded runner result and return its instruction total."""
    result = get_object(document, "result")
    if result.get("schema") != "gamebloke.result/1":
        refuse("sample-malformed", "result: unexpected schema")
    if result.get("status") != "TIMEOUT":
        refuse("sample-refused", "result: status is %r, expected TIMEOUT"
               % (result.get("status"),))
    if result.get("reason") != "cycle-budget":
        refuse("sample-refused", "result: reason is %r, expected cycle-budget"
               % (result.get("reason"),))
    fixture = get_object(result.get("fixture"), "result.fixture")
    if fixture.get("rom_sha256") != PINNED_FIXTURE_SHA256:
        refuse("sample-refused",
               "result.fixture.rom_sha256 differs from the pinned digest")
    phase10 = get_object(result.get("phase10"), "result.phase10")
    frame = get_object(phase10.get("frame"), "result.phase10.frame")
    if frame.get("state") != "valid":
        refuse("sample-refused", "result.phase10.frame.state is %r, expected valid"
               % (frame.get("state"),))
    time_node = get_object(result.get("time"), "result.time")
    budget = parse_decimal(
        time_node.get("budget_cycles"), "result.time.budget_cycles")
    if budget != PINNED_BUDGET_CYCLES:
        refuse("sample-refused",
               "result.time.budget_cycles is %d, expected %d"
               % (budget, PINNED_BUDGET_CYCLES))
    return parse_decimal(
        time_node.get("instructions"), "result.time.instructions")


def render_line(frames: int, instructions: int, seed: int, ceiling: int,
                margin_percent: int, wall_ms: int, result: str,
                reason: str) -> str:
    """Render the stable gate line shared by the pass and fail paths."""
    return ("phase71-instructions: frames=%d instructions=%d seed=%d "
            "ceiling=%d margin_percent=%d wall_ms=%d result=%s reason=%s"
            % (frames, instructions, seed, ceiling, margin_percent, wall_ms,
               result, reason))


def evaluate(document: Any, frames: int, seed: int, wall_ms: int
             ) -> Tuple[str, int]:
    """Return the gate line and exit code for one parsed runner result.

    ``wall_ms`` is rendered for the report only; the verdict is computed from
    the instruction total alone.
    """
    validate_frames(frames)
    if isinstance(seed, bool) or not isinstance(seed, int) or \
            not 0 <= seed <= MAX_SEED_INSTRUCTIONS:
        refuse("seed-invalid",
               "seed must be an integer in 0..%d" % MAX_SEED_INSTRUCTIONS)
    instructions = extract_instructions(document)
    effective = instructions + seed
    reason = ceiling_verdict(effective)
    result = "PASS" if reason is None else "FAIL"
    line = render_line(frames, instructions, seed, CEILING_20_FRAMES,
                       MARGIN_PERCENT, wall_ms, result,
                       "none" if reason is None else reason)
    return line, (0 if reason is None else 1)


def run_runner(runner: Path, fixture: Path, frames: int) -> Tuple[bytes, int]:
    """Run the runner in a bounded subprocess and return stdout and wall time."""
    argv = [str(runner), "--rom", str(fixture), "--frames", str(frames)]
    start = time.monotonic()
    try:
        completed = subprocess.run(
            argv, capture_output=True, timeout=PROCESS_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        refuse("sample-timeout",
               "the runner exceeded %.0fs" % PROCESS_TIMEOUT)
    except OSError as exc:
        refuse("sample-launch-failed", exc.__class__.__name__)
    wall_ms = int(round((time.monotonic() - start) * 1000.0))
    if completed.returncode not in (0, 1):
        refuse("sample-refused", "runner exit %d" % completed.returncode)
    return completed.stdout, wall_ms


def check_command(args: argparse.Namespace) -> int:
    frames = validate_frames(args.frames)
    runner = Path(args.runner)
    fixture = Path(args.fixture)
    require_regular(runner, "runner")
    require_regular(fixture, "fixture")
    stdout, wall_ms = run_runner(runner, fixture, frames)
    try:
        document = strict_json_bytes(stdout, RESULT_LIMIT, "runner stdout")
    except BenchError as exc:
        refuse(getattr(exc, "code", "sample-malformed"),
               getattr(exc, "detail", str(exc)))
    line, code = evaluate(document, frames, args.seed_instructions, wall_ms)
    print(line)
    return code


def bounded_int(low: int, high: int):
    def convert(text: str) -> int:
        try:
            value = int(text, 10)
        except ValueError:
            raise argparse.ArgumentTypeError("not an integer")
        if not low <= value <= high:
            raise argparse.ArgumentTypeError("outside %d..%d" % (low, high))
        return value
    return convert


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        refuse("arguments-invalid", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase71_instructions.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    check = sub.add_parser(
        "check", help="run the pinned fixture and gate the instruction total")
    check.add_argument("--runner", required=True)
    check.add_argument("--fixture", required=True)
    check.add_argument("--frames", type=bounded_int(1, 1800),
                       default=PINNED_FRAMES)
    check.add_argument("--seed-instructions",
                       type=bounded_int(0, MAX_SEED_INSTRUCTIONS), default=0,
                       help="test-only instruction seed (default 0)")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "check":
            return check_command(args)
        refuse("arguments-invalid", "a subcommand is required")
    except Phase71Error as exc:
        print("phase71-instructions: result=FAIL reason=%s detail=%s"
              % (exc.code, exc.detail), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
