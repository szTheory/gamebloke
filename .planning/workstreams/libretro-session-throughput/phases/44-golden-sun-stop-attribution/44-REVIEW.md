---
phase: 44-golden-sun-stop-attribution
reviewed: 2026-12-06T00:00:00Z
depth: deep
files_reviewed: 13
files_reviewed_list:
  - docs/verification.md
  - scripts/golden-sun/Dockerfile
  - scripts/golden-sun/controls.sh
  - tests/ci_gates.cmake
  - tests/gates/phase44_container.py
  - tests/gates/phase44_docker_stub.py
  - tests/gates/phase44_docker_stub.sh
  - tests/gates/phase44_testutil.py
  - tests/gates/phase44_trace.py
  - tests/gates/test_phase43_profile.py
  - tests/gates/test_phase44_container.py
  - tests/gates/test_phase44_trace.py
  - tests/inventory/ci.txt
findings:
  critical: 0
  warning: 6
  info: 6
  total: 12
status: issues_found
---

# Phase 44: Code Review Report

**Reviewed:** 2026-12-06
**Depth:** deep
**Files Reviewed:** 13
**Status:** issues_found

## Summary

No owner ROM, private/ content or Docker daemon was opened or run; review covered code, tracked docs and the hermetic
test (351 tests, about 11 s, passes against the 60 s TIMEOUT).

Owner-file safety holds up. `validate_rom_path` accepts only the exact relative string, lstat-checks each component by
exact name and never opens or lists. The real-ROM and decoy containers both go through the one `create_argv`
(read-only rootfs, network none, ipc none, cap-drop ALL, no-new-privileges, one readonly bind, /scratch tmpfs).
`run_attempts` calls `inspect_code` before `start` on every attempt, and `start` is unreachable on a mismatch. The
sensitivity builder refuses any source that is not a `decoy-*` regular file directly under the private root. Evidence
and receipts use O_EXCL with 0600. Stdout and stderr carry stable codes and counts only. No home paths or ROM-derived
values appear in tracked files. The SWI decode matches the spec (Thumb: opcode <= 0xFFFF, low byte; ARM: low 24 bits).
The script-entry identity fix is correct (the `__main__` copy re-imports `phase44_trace`, so `main()` and the container
module share one `TraceError`). The CI test is hermetic, has no speed threshold, uses TIMEOUT 60 (allowed set), and the
ci.txt row and `ROW_AFTER` edit are consistent and sorted. The docs section matches 44-TRACE.md (outcome, 34935/265,
thumb/0x0b/0x08006864, 12118 records, build identity) and carries the ceiling sentence verbatim.

No blockers. The warnings are validator and robustness gaps, confirmed by direct execution where noted.

## Warnings

### WR-01: Record validator accepts unconstrained free text in Attempts status and reason cells [FIXED]

**File:** `tests/gates/phase44_trace.py:1150-1200` (`_check_attempts`); phrase lists at `926-928`
**Issue:** Columns 3 (status) and 4 (reason) of the Attempts table are never grammar-checked. Only equality across
attempts, the baseline-versus-header reason match, and the TIMEOUT-versus-`none` link are enforced. I replaced the
status cell on all three runner rows with `GUEST_STOP the game reads its cartridge save fine`, and
`validate_record` returned `outcome=executed stop_reason=no-bios-swi`. The overreach and backup phrase lists are
substring lists ("no save device", "playab", and so on), so any claim phrased differently passes. This weakens the
"refuses overclaims" guarantee for the tracked record. Every other header and table value has a grammar.
**Fix:** Validate row[3] against a status grammar (`GUEST_STOP|TIMEOUT|REFUSED|...`, or a TOKEN regex over uppercase
and underscore) and row[4] against `TOKEN`. Add a negative test with a free-text status.

### WR-02: Backup scan treats every address >= 0x0E000000 as SRAM/Flash [FIXED]

**File:** `tests/gates/phase44_trace.py:376-379`
**Issue:** `address >= SRAM_FLASH_BASE` has no upper bound. The SRAM/Flash window is 0x0E000000-0x0FFFFFFF.
`scan_backup([{"category":2,"address":0x7FFFFFFF}])` reports `sram_flash: 1, first_sram_flash: 0x7fffffff`. Open-bus
accesses at 0x10000000 and above would be counted as backup-region access, so `backup_region_access: observed` can
be wrong and the outcome class can flip to `swi-stop-after-backup`. This is not triggered by the recorded run
(`none-observed`), and the error is in the conservative direction, but the classifier is wrong.
**Fix:** Add an upper bound constant (`SRAM_FLASH_END = 0x0FFFFFFF`) and test
`SRAM_FLASH_BASE <= address <= SRAM_FLASH_END`. Add a boundary test at 0x0FFFFFFF and 0x10000000.

### WR-03: ROM identity is not re-validated before each container create, and the post-run check is weak [FIXED]

**File:** `tests/gates/phase44_container.py:1407-1423, 1478-1480, 1498`
**Issue:** `validate_rom_path` runs at command start, and `run_gate` then runs the whole decoy control suite (minutes).
`run_attempts` mounts `ready["rom_path"]` for three creates without re-lstat-ing it. A path component swapped for a
symlink in between would be bind-mounted, because Docker resolves it. The inspect gate only compares the Source string
it was given, so it does not catch this. `_rom_changed` runs after all attempts and compares only size and mtime_ns,
not st_dev/st_ino, and it fires only after the container has already read the file. The threat is local and
owner-only, but the safety focus asks for "no code path mounts anything but the validated path".
**Fix:** Call `validate_rom_path` plus `stat_rom` immediately before every `create_argv` in `run_attempts`. Record
`st_dev` and `st_ino` in `stat_rom` and compare them in `_rom_changed`.

### WR-04: Cleanup removes containers on name prefix alone, with no label check [FIXED]

**File:** `tests/gates/phase44_container.py:437-469, 497-501`
**Issue:** Images are guarded by repo regex plus the `gamebloke.task` label, but containers are force-removed
(`rm -f`) if their name merely starts with `gamebloke-golden-sun-`. `NAME_RE`, the full task-name shape, is not
applied in cleanup. `_inspect_name` also resolves any reference `docker inspect` accepts. A foreign container that
happens to carry the prefix would be killed and removed. This is the "never touches foreign resources" requirement,
only partly met.
**Fix:** In `cleanup_resources`, require `NAME_RE.match(name)`. Also require `Config.Labels["gamebloke.task"]` from
the inspect document before adding the name to `present`. Test with a foreign prefixed container lacking the label.

### WR-05: Malformed observation files crash with a raw traceback instead of a stable refusal [FIXED]

**File:** `tests/gates/phase44_trace.py:514-541, 1744-1750`; `phase44_container.py:1522-1544`
**Issue:** `_check_observation` validates `observed.attempt` only as a dict, then indexes `["refusal_code"]`, `["ran"]`,
`["machine"]` and so on directly. `main()` catches only `BenchError`. A hand-edited or truncated observation passed to
`check-observation`, `finalize-observation` or `render-record` raises KeyError or TypeError, a traceback with exit 1.
That breaks the documented stable-code contract (exit 2) and prints host paths to stderr.
**Fix:** Validate the required attempt keys and types in `_check_observation` (or wrap the handler in
`except (KeyError, TypeError, ValueError)` and re-raise `observation-malformed`).

### WR-06: Hermetic CI test hard-depends on exactly one 44-TRACE.md under .planning [FIXED]

**File:** `tests/gates/test_phase44_trace.py:1395-1401, 1652-1662`
**Issue:** `TrackedRecordTests`, `TrackedOptionsTests` and `DocsTests` glob `.planning/**/44-TRACE.md` and fail if there
are zero or several matches. Milestone cleanup and archiving (`gsd-cleanup`) moves phase directories, and a second
workstream copy would also break it. Either one turns the CI gate red without any code change. It also couples CI to
planning layout.
**Fix:** Keep the tracked record at a stable path (or an explicit constant) and fail with a clear message naming the
cleanup or archive risk. Alternatively let the archive step update the path in the test.

## Info

### IN-01: Dead code in the Docker client and elsewhere

**File:** `tests/gates/phase44_container.py:371-389, 1116, 1156-1166, 278`
**Issue:** `_run_with_stdin` and the `stdin_bytes` parameter are never passed by any production caller (the stub
transport only forwards them). The only reader of its stdout is `communicate()` after the process finishes, so the cap
is applied after the whole output is already in memory. `ATTEMPT_TIMEOUT` is unused (`session.start` hardcodes 300.0).
`size_plausible` in `stat_rom` is never consumed. `if not lines` in `split_attempt_output` is unreachable after the
marker check.
**Fix:** Remove them, or use `ATTEMPT_TIMEOUT` and `size_plausible` and delete the rest.
**Category:** necessity (provable from repo grep)

### IN-02: `docker create` may fall back to a registry pull for a missing task tag [FIXED]

**File:** `tests/gates/phase44_container.py:103-110`
**Issue:** `create_argv` has no `--pull never`. If the local `gamebloke-golden-sun-runner:<sha12>` tag vanished between the
gate and create, Docker would try Docker Hub. The inspect gate then rejects an image-ID mismatch before start, so
nothing runs, but the pull is an unwanted network action.
**Fix:** Add `--pull never` to `create_argv`, and mirror it in the stub parser and `check_inspect` tests.

### IN-03: `check_inspect` accepts any extra SecurityOpt entries [FIXED]

**File:** `tests/gates/phase44_container.py:239-242`
**Issue:** It only requires that `no-new-privileges` is present. `seccomp=unconfined` or `apparmor=unconfined` in the list
would pass. `create_argv` never emits them, so this matters only against daemon-injected defaults.
**Fix:** Compare the set of entries against the expected set, ignoring daemon-added `name=...` entries only if proven
necessary.

### IN-04: Control-row ordering is not enforced by the record validator

**File:** `tests/gates/phase44_trace.py:1103-1122`
**Issue:** `_check_controls` checks each row but not fail-fast shape (all rows after the first fail are `not-run`; all
rows before it pass). A blocked record with `pass` rows after a `fail` row validates.
**Fix:** Enforce monotone order: `pass*`, then at most one `fail`, then `not-run*`.

### IN-05: Parity scratch directory is reused between user passes

**File:** `tests/gates/phase44_container.py:939-946, 1040-1048`
**Issue:** The host parity trace path (`scratch/<kind>.jsonl`) is shared by the 65534 and root passes. If the host runner
failed to write on the second pass, a stale trace from the first would be read.
**Fix:** Delete the trace file before each host run, or use a per-pass subdirectory.

### IN-06: Redundant base-image guard order in cleanup

**File:** `tests/gates/phase44_container.py:446-450`
**Issue:** The `ubuntu` prefix and BASE_IMAGE checks are strictly subsumed by `TASK_IMAGE_RE`, which would refuse them
anyway with a different code. This is harmless defense in depth, but it is dead for the base image since the regex
runs second and never sees it.
**Fix:** Keep as documentation, or drop and rely on the regex.
**Category:** necessity (judgment)

---

_Reviewed: 2026-12-06_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
