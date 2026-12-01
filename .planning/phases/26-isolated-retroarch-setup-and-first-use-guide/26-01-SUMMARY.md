---
phase: 26-isolated-retroarch-setup-and-first-use-guide
plan: "01"
subsystem: infra
tags: [retroarch, libretro, python, ctest, path-safety]
requires:
  - phase: 25-installable-libretro-core-and-relocated-module-proof
    provides: [Installed Gamebloke Libretro module and matching metadata]
  - phase: 24.1-diagnostic-libretro-session-foundation
    provides: [Project-authored BIOS-free Libretro diagnostic]
provides:
  - Refusal-first helper that prepares a contained RetroArch config and prints a POSIX command without launching RetroArch.
  - Required synthetic CTest for installed-pair selection, diagnostic binding, isolated config paths, and refusal/recovery controls.
affects: [Phase 26 Plan 02 first-use guide, Phase 27 RetroArch discovery and presentation]
actuals:
  tokens: 8970
  tasks: 2
  commits: 5
commits: 5
plan_head_before: 5142e62619906bdbdb802ebd54e6f4d4052dbc5d
plan_head_after: 730a54d145bff1785898e65c271a79ef57d6ab09
tech-stack:
  added: [Python 3 standard library, unittest, CTest]
  patterns: [Refusal-first path validation, synthetic no-launch preflight]
key-files:
  created: [scripts/prepare-retroarch.py, tests/retroarch_preflight_test.py]
  modified: [tests/core.cmake, tests/inventory/ci.txt, scripts/linux-lane.sh]
key-decisions:
  - "Bind the selected diagnostic to the checkout manifest, exact authored source revision, fixed generated path, and image digest."
  - "Keep all config write paths under an existing empty task root and render the launch command for inspection only."
  - "Support Linux x86_64 and macOS arm64 module layouts; refuse other host pairs."
patterns-established:
  - "Synthetic CTest uses only a 1024-byte generated stand-in and a fake executable marker."
  - "Refused paths preserve task, install, profile, and external playlist sentinels; a fresh task root remains usable."
requirements-completed: [SETUP-01]
coverage:
  - id: D1
    description: "Prepare an isolated command for the installed module and exact BIOS-free diagnostic, with contained mutable paths and refusal-first validation."
    requirement: SETUP-01
    verification:
      - kind: integration
        ref: "retroarch.setup.preflight (CTest), tests/retroarch_preflight_test.py"
        status: pass
    human_judgment: false
duration: "not measured"
completed: 2026-12-01
status: complete
---

# Phase 26 Plan 01: Isolated RetroArch Preparation Summary

**The Python helper now validates the installed core and manifest-bound diagnostic, prepares a task-local config, and prints an isolated direct-load command without running RetroArch.**

## Performance

- **Duration:** Not measured; the delegated execution start timestamp was not captured.
- **Started:** Not captured.
- **Completed:** 2026-12-01T06:06:59Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Added `scripts/prepare-retroarch.py` with required `--prefix`, `--diagnostic`, `--task-root`, and `--retroarch` arguments plus an optional exact `--core` override. It checks the installed module and metadata, binds the generated `.gba` to the project manifest and source revision, reads at most 1,025 image bytes, and verifies the image digest.
- The helper writes a fresh `retroarch.cfg` below an existing empty task root, routes RetroArch's mutable path settings there, sets config-save, content-history, and core-info-cache controls off, and prints a shell-quoted `env XDG_CONFIG_HOME=… TMPDIR=…` command. It contains no process launch or shell execution.
- Added `retroarch.setup.preflight` as a required CTest in the `ci` lane. Synthetic positive and refusal cases cover both supported suffixes, unsupported platforms, wrong selections, traversal and symlink paths, unsafe config values, task-root containment, sentinel preservation, and fresh-root recovery.
- Added the distribution `python3` package to the Linux `ci`, `compile`, and `runner-audio` container lanes that configure the CTest-enabled `ci` lane.

## Verification

- Configured a unique ignored build directory and ran the targeted preflight: `cmake -S . -B "$phase26_test" -DGBL_LANE=ci -DCMAKE_BUILD_TYPE=Release`, then `ctest --test-dir "$phase26_test" --output-on-failure --no-tests=error -R '^retroarch[.]setup[.]preflight$'`. Final result: 1/1 test passed in 0.31 seconds; CMake found Python 3.14.4 (minimum 3.8).
- `bash -n scripts/linux-lane.sh`, `sh -n scripts/linux-lane.sh`, and `git diff --check` passed.
- The CTest used synthetic module, metadata, source, and diagnostic files. A fake executable's marker, profile sentinels, and an external playlist sentinel stayed unchanged; the task-local BIOS-free system directory stayed empty.
- The config key names were checked against [upstream RetroArch configuration.c](https://github.com/libretro/RetroArch/blob/master/configuration.c#L2088-L2180). The upstream Unix startup path reads `XDG_CONFIG_HOME` for its config base on the relevant Unix path ([platform_unix.c](https://github.com/libretro/RetroArch/blob/master/frontend/drivers/platform_unix.c#L3458-L3473)). This preflight proves the emitted arguments and config contents only; it does not establish how every RetroArch build handles `TMPDIR`, macOS application defaults, runtime writes, core discovery, audio, or video presentation.
- No RetroArch process was launched; no owner files, real diagnostic output, BIOS, or other real content were inspected.

## Task Commits

1. **Task 1: Prepare and observe one complete isolated direct launch command** — `deb1d93` (`feat`)
2. **Task 2: Prove unusable selections and escaped writes stop preparation** — `60246b6` (`test`, RED), `e2a887e` (`fix`, GREEN), `40bd481` (`fix`), `730a54d` (`test`)

Task 2 RED evidence at `.gsd/tdd-evidence/26-01/unsupported-platform-red.json` was accepted as `RED_EVIDENCE_OK`; the named unsupported-platform assertion failed before the implementation change and passed afterward.

## Files Created/Modified

- `scripts/prepare-retroarch.py` — Validates inputs and prepares the isolated config and displayed command.
- `tests/retroarch_preflight_test.py` — Content-free command, config, refusal, recovery, and no-side-effect checks.
- `tests/core.cmake` — Registers the bounded Python preflight for the `ci` lane.
- `tests/inventory/ci.txt` — Adds the canonical test inventory entry.
- `scripts/linux-lane.sh` — Installs distribution Python in the container presets that configure `ci`.

## Decisions Made

- Keep the displayed command as argv data rendered with `shlex.join()`; the helper never executes it.
- Accept only the manifest's exact local-only, project-authored, no-BIOS fixture and the fixed generated path bound to its source and image digests.
- Treat the preflight as command-preparation evidence. RetroArch runtime behavior remains outside this plan.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Use a canonical ignored test root for symlink-sensitive macOS checks**
- **Found during:** Task 1
- **Issue:** The host's default temporary directory path included a symlinked ancestor, which correctly triggered the helper's refusal-first path policy in the synthetic test.
- **Fix:** Put the synthetic checkout under a unique temporary directory in the ignored project `build/` tree; `TemporaryDirectory` removes it after each test.
- **Files modified:** `tests/retroarch_preflight_test.py`
- **Verification:** The final targeted CTest passed and the task-owned test directories were absent afterward.
- **Committed in:** `deb1d93`

**2. [Rule 1 - Bug] Reject surrogate-escaped path values before creating output**
- **Found during:** Task 2
- **Issue:** Filesystem round-tripping alone could preserve a surrogate-escaped value, allowing config encoding to fail after output-directory creation.
- **Fix:** Reject surrogate code points before path resolution or writes and test quote, backslash, control-character, and undecodable cases.
- **Files modified:** `scripts/prepare-retroarch.py`, `tests/retroarch_preflight_test.py`
- **Verification:** The refusal matrix passed with empty task roots and preserved sentinels.
- **Committed in:** `40bd481`

**Total deviations:** 2 auto-fixed (1 Rule 1 bug, 1 Rule 3 blocking issue)  
**Impact on plan:** Both fixes preserve the requested path-safety contract and stay within the synthetic preflight scope.

## Issues Encountered

The initial TDD evidence record used a class-qualified target name that the unittest report did not emit. The record now names the exact failing method, and the GSD evidence checker accepted the unchanged captured report.

## User Setup Required

None. The helper requires a locally installed Phase 25 component, the project-generated diagnostic, a chosen empty task directory, and an explicit RetroArch executable path when used; this plan did not ask the owner to run those commands.

## Next Phase Readiness

Plan 26-02 can document the verified preparation interface and its limits. This does not qualify RetroArch discovery or visible presentation; those remain for the separate Phase 27 gate.

## Self-Check: PASSED

- Confirmed all five created or modified source files exist.
- Confirmed task commits `deb1d93`, `60246b6`, `e2a887e`, `40bd481`, and `730a54d` are ancestors of the plan head.
- Confirmed the final plan-head measurement is `730a54d145bff1785898e65c271a79ef57d6ab09`.

---
*Phase: 26-isolated-retroarch-setup-and-first-use-guide*  
*Completed: 2026-12-01*

