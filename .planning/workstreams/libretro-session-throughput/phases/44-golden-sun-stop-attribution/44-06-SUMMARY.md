---
phase: 44-golden-sun-stop-attribution
plan: 06
subsystem: testing
tags: [dockerfile, decoy-controls, sensitivity-probes, parity, build-receipt, hermetic]
requires: ["44-05"]
provides:
  - "scripts/golden-sun/Dockerfile: two-stage build of gamebloke-run on the digest-pinned ubuntu 26.04 base"
  - "scripts/golden-sun/controls.sh: nine control lines and two identity lines, zero-byte appends to named probe paths only"
  - "tests/gates/phase44_container.py: run_build, verify_context, make_decoy, parse_control_output, parity_difference, run_controls, observation_fields, build and controls subcommands"
affects: [44-07, 44-08, 44-09, 44-13]
tech-stack:
  added: []
  patterns: ["clone-snapshot build context", "decoy-only control gate with per-denial sensitivity proof", "fail-fast row mapping through CONTROL_REASON"]
key-files:
  created:
    - scripts/golden-sun/Dockerfile
    - scripts/golden-sun/controls.sh
  modified:
    - tests/gates/phase44_container.py
    - tests/gates/test_phase44_container.py
key-decisions:
  - "The build context is a full-history git clone --no-hardlinks snapshot of a clean tree; verify_context refuses a private entry, a shallow or .git-less clone, a wrong HEAD and a missing Dockerfile before any docker build."
  - "run_controls has no ROM parameter; every mount source is a decoy created under the realpath of the private root, named like the owner file and mirroring the requested mode."
  - "A denial row passes only when the real-shape container reports denied AND a decoy-only weakened container (root, default caps, writable rootfs and mount, bridge network, default ipc) reports ok for the same probe."
  - "The retry as 0:0 happens only when the first failing row is decoy-readable; retry containers use a -root role suffix."
requirements-completed: []
duration: 70min
completed: 2026-12-06
status: complete
actuals:
  tokens: 70000
  tasks: 2
  commits: 2
plan_head_before: f4fd6017a0c69dae143809ae513b4055bbb4cbfc
plan_head_after: d673ccad83b8a7d1af6f374b2ff2663ac500b418
---

# Phase 44 Plan 06: Dockerfile, decoy controls and parity Summary

The Linux image recipe, the in-container controls script and the host-side `build` and `controls` gate now exist and are proven offline against the stub docker. No real image was built, no container ran against Docker, and no ROM file or `private/owner-roms` content was touched; that starts in plan 08.

## What was built
- **Dockerfile**: both FROM lines carry the same digest as scripts/linux-lane.sh (a test compares the texts). Stage 1 installs the Ubuntu packages, runs `cmake --preset ci`, builds only `gamebloke-run`, writes the two synthetic control ROMs with the helper's `write-control-roms`, makes the ROMs and toolchain file world-readable (so uid 65534 can run the parity ROMs) and records `cmake=...;gcc=...;arch=...`. Stage 2 has no installer or network tool and copies exactly the binary, ROMs, toolchain and digest files and `controls.sh`; `/rom/in.gba` and `/scratch` exist; no USER or ENTRYPOINT; no mention of the private tree.
- **controls.sh**: POSIX sh. Each denial probe is a zero-byte append in a subshell (cannot change a mounted file even if denial were broken); network is denied only when the connect fails and the only interface is `lo`; shm only when `/dev/shm` is not in `/proc/mounts`; decoy-readable reads one block to `/dev/null` and tests a non-zero size; identity prints the in-container binary sha256 and the toolchain line. It prints no file content and is never in an attempt command (tested).
- **`build`**: refuses a dirty tree (tree-dirty) before any Docker call, records commit, base digest, task image ref (`gamebloke-golden-sun-runner:` + 12 hex) and image id in a 0600 exclusive receipt, keeps the build output only in a 0600 log beside it, and records blocked docker-unavailable, base-image-unavailable and image-build-failed. The context is a fresh temp clone removed in a finally block.
- **`controls`**: for each user candidate it creates a decoy, builds the controls container with the shared argument builder, inspects BEFORE any start, starts it, runs the sensitivity container on a second decoy, then (only if every earlier row passed) two parity containers compared with the host runner on the same control ROM bytes (status, reason, cycles, instructions, rom digest, first exception, trace count). Rows are fail-fast in CONTROL_IDS order and the first failure maps through CONTROL_REASON. Receipt is private (0600, exclusive); `observation_fields` renders the plan 02 `identity` and `controls` fields (identity dropped for no-build reasons).
- **Tests** (new, 134 tests in the container module, 246 in the one registered module): DockerfileTests, ControlsScriptTests, BuildTests, DecoyTests, ControlGateTests, SensitivityControlTests. A mutation spot check (live-probe condition removed, retry on any failure, inspect gate skipped, private-entry check removed, trace-count compare removed) fails the suite each time.

## Verification
- Task 1 and task 2 plan verify commands pass: clone-shaped context configured with `cmake --preset ci`, not shallow, no private entry; 35 tests in the three task 1 classes OK; 25 tests in the two gate classes OK; `test_phase44_trace` (246 tests, includes the container classes) OK; `def run_controls` appears once; `sh -n`, `check-traps.sh`, `hygiene.sh --tree` ok.
- Only the four files in files_modified changed; scripts/linux-lane.sh, CMake files, CI inventory and workflows, src/, include/, runner/ and adapters/ are untouched.
- Temp resources: the host probe directory was removed; no Docker resource was created.

## Deviations from Plan
- [Rule 3 - Blocking] Build timeout is 1300 s, not 1800 s: `run_bounded` refuses a timeout above its 1320 s maximum and phase35_benchmark.py is out of scope.
- [Rule 2 - Missing critical] `DockerClient` gained a `last_stderr` attribute (plan 05 code) so the private build log holds docker's stderr progress; behavior is otherwise unchanged and the 05 tests pass.
- Extra roles: the retry attempt names its containers `controls-root`, `sensitivity-root`, `parity-*-root`; the receipt also holds the raw `real_observed` map, `parity` detail and `inspect_code` (private only).
- Extra tests beyond the listed behaviors: DecoyTests, output-parser one-fault cases, command wiring tests.

## Notes for later plans
- A controls container that fails inspect is never started, so the tracked record's `binary_sha256` and `toolchain` cannot be read for an `inspect-mismatch` outcome while plan 02's blocked-record validator requires every identity key after the build. Plan 07/08 must either record this outcome with the receipt's `not-run` identity (validator change owned by plan 02/07) or decide how to supply a digest. `observation_fields` returns what exists and does not invent values.
- The real docker `Mounts[].Source` on Docker Desktop may differ from the realpath of the decoy (VM path translation); check_inspect compares exactly, so an `inspect-mount` mismatch there is a plan 08 finding, not a harness bug.
- The `build` command needs the commit to include scripts/golden-sun/ (committed here), so run it from a clean tree at or after d673cca.

## Known Stubs
None.

## Threat Flags
None beyond the plan's threat model (T-44-11, T-44-12, T-44-13, T-44-SC mitigations implemented and tested).

## Self-Check: PASSED
- scripts/golden-sun/Dockerfile, scripts/golden-sun/controls.sh, tests/gates/phase44_container.py and tests/gates/test_phase44_container.py exist.
- Commits 4e4d6d1 and d673cca are ancestors of HEAD.
