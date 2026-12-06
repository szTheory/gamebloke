---
phase: 44-golden-sun-stop-attribution
plan: 05
subsystem: testing
tags: [container-envelope, docker-stub, save-denial, cleanup-guard, hermetic]
requires: ["44-04"]
provides:
  - "tests/gates/phase44_container.py: create_argv, sensitivity_argv, mount_arg, check_inspect, DockerClient, split_attempt_output, attempt_wrapper, cleanup_resources, list_leftovers, register_commands"
  - "tests/gates/phase44_docker_stub.py and .sh: offline docker stub with scenarios, derived control lines and an invocation log"
  - "cleanup subcommand in the one phase44_trace.py parser (private-dependent)"
affects: [44-06, 44-07, 44-13]
tech-stack:
  added: []
  patterns: ["one argv builder for decoy controls and real attempts", "in-process fake transport with two shell smoke tests", "lazy command registration through register_commands"]
key-files:
  created:
    - tests/gates/phase44_container.py
    - tests/gates/phase44_docker_stub.py
    - tests/gates/phase44_docker_stub.sh
    - tests/gates/test_phase44_container.py
  modified:
    - tests/gates/phase44_trace.py
    - tests/gates/test_phase44_trace.py
key-decisions:
  - "Container test classes are imported into test_phase44_trace.py (TestCase subclasses only), so the one registered CTest module runs 182 tests in about 2 s."
  - "The wrapper prints a blank line before each marker and the splitter drops blank lines and trailing newlines, so a result JSON or trace without a final newline cannot glue to a marker."
  - "Cleanup validates every container name and image before removing anything; a foreign name or image raises and nothing is removed."
requirements-completed: []
duration: 55min
completed: 2026-12-06
status: complete
actuals:
  tokens: 60000
  tasks: 3
  commits: 2
plan_head_before: f65ddc03fefe99f41d121120c08948b206799fc1
plan_head_after: df132b37f335b413800ffd5de1572a37ea67a834
---

# Phase 44 Plan 05: Container safety envelope Summary

The container safety envelope now exists in code and is proven offline: one invariant `docker create` argument builder, a decoy-only weakened variant, an inspect gate that returns codes only, an allow-listed bounded Docker client, an output splitter, and a name-guarded cleanup, all exercised against a stub docker with no daemon.

## What was built
- `create_argv` builds the one argument list (read-only rootfs, no network, no ipc, all caps dropped, no-new-privileges, pids/cpu/memory limits, no log driver, chosen user, 64 MiB noexec /scratch tmpfs, exactly one readonly single-file `--mount` with the source CSV-quoted, task labels, task name prefix). A source with a quote, newline, NUL or a relative path is refused as mount-src-invalid.
- `sensitivity_argv` weakens only the named protections (rootfs, mount, network, ipc, caps) and accepts only a regular, non-symlink decoy file in a `decoy-` directory directly under the given private root; its signature has no ROM parameter.
- `check_inspect` refuses 16 one-fault mutations with stable inspect-* codes and never returns a path; the bind source is compared with an in-memory value.
- `DockerClient` allow-lists version, image inspect, pull, build, create, inspect, start, rm, rmi, ps, images, kill (prune, system, run, exec, cp are refused before any call), uses argument lists and `run_bounded` (process group kill on timeout, output cap), or an injected transport.
- `split_attempt_output` and `attempt_wrapper`: GBL44-TRACE and GBL44-RC marker lines, wrapper always exits 0 and writes only /scratch/t.jsonl.
- `cleanup_resources` / `list_leftovers` / `cleanup` subcommand: removes only containers whose inspected name starts with gamebloke-golden-sun- and only the task image repository carrying the task label; the base image is protected; no prune; receipt (0600, exclusive create) with containers_removed, image_removed, failed, leftovers, clean.
- Stub docker: derives control lines from the recorded create arguments (weakened containers report probes that succeed), 14 scenarios, role-output environment, foreign containers, 97 for every unknown or broad command.
- phase44_trace.py: `build_parser` registers container commands lazily and unions private-dependent names; the script entry runs through the normal module so container-raised refusals exit 2 with their code.

## Commits
- 44ef020: container module and docker stub (task 1 and 2 code, task 3 cleanup code)
- df132b3: tests (container tests, hook, SubprocessEntryTests, ImportedSuiteTests) and the phase44_trace.py hook

## Verification
- Plan verify for tasks 1 to 3 pass: 37 tests (task 1 classes), 11 (client and smoke), 13 (cleanup and entry); `test_phase44_trace` 182 tests OK; phase41 and phase43 modules OK.
- `scripts/check-traps.sh` ok, `scripts/hygiene.sh --tree` ok, `cleanup --help` lists receipt-name, stub wrapper executable, wrapper literal appears 0 times in the container tests (limit 3).
- Files changed: only the six in files_modified. scripts/linux-lane.sh, tests/gates/linux_snapshot_docker.sh, CI inventory and workflows untouched. No Docker container, image or private file was created or read.

## Deviations from Plan
- [Rule 3 - Blocking] The existing parser dispatches through `set_defaults(handler=...)`, not `func`; the new hook uses `handler` to match, so no dispatch edit was needed in `main`.
- Tasks 1 to 3 shared files and were committed as one code commit and one test commit instead of three.
- Cleanup receipt reports `containers_removed` as a count, `image_removed` as a boolean.
- Extra tests beyond the listed behaviors: stub behavior tests (StubBehaviorTests), HookTests, wrapper execution with a fake runner.

## Known Stubs
None. The docker stub is a deliberate test double; real Docker use starts in later plans.

## Threat Flags
None beyond the plan's threat model; T-44-08 to T-44-10 mitigations are implemented and covered by the mutation and allow-list tests.

## Self-Check: PASSED
