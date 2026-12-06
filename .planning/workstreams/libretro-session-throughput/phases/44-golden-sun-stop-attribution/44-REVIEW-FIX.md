---
phase: 44-golden-sun-stop-attribution
fixed_at: 2026-12-06T00:00:00Z
review_path: .planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/44-REVIEW.md
iteration: 1
findings_in_scope: 8
fixed: 8
skipped: 0
status: all_fixed
---

# Phase 44: Code Review Fix Report

Scope: WR-01..WR-06 plus IN-02 and IN-03. IN-01, IN-04..IN-06 were not in scope and remain open.
Verification ran in the main checkout (`workflow.use_worktrees=false`): the three unittest modules,
`hygiene.sh --tree`, `check-traps.sh`, and `ctest -R 'gates[.]phase(37|41|43|44)'` all pass.
`gates.phase44.trace.unit` takes about 11.6 s of its TIMEOUT 60. The tracked `44-TRACE.md` and
`44-G4-OPTIONS.md` still pass `validate-record` and `validate-options` unchanged. No owner ROM,
private/ evidence or Docker daemon was touched.

## Fixed Issues

### WR-01: Attempts status and reason grammar
**Files:** `tests/gates/phase44_trace.py`, `tests/gates/test_phase44_trace.py`
**Commit:** d631e24
**Fix:** Row status must be in the closed runner status set (`RUNNER_STATUSES`, from `runner/result.c`) and
the reason must match the stable-symbol TOKEN grammar. Three mutation cases (free-text status, free-text
reason, unknown status token). Requires human verification: the status set is mirrored from the runner by hand.

### WR-02: SRAM/Flash window bounded
**Files:** `tests/gates/phase44_trace.py`, `tests/gates/test_phase44_trace.py`
**Commit:** d631e24
**Fix:** `0x0E000000 <= address <= 0x0FFFFFFF`; addresses at or above 0x10000000 count as neither region.
Boundary tests at 0x0DFFFFFF, 0x0E000000, 0x0FFFFFFF, 0x10000000, 0x7FFFFFFF, 0xFFFFFFFF. Hardware mirror rules
were not modelled; out-of-range is treated as unmapped-other. Requires human verification.

### WR-03: ROM re-validated before each create
**Files:** `tests/gates/phase44_container.py`, `tests/gates/test_phase44_container.py`
**Commit:** b05ef01
**Fix:** `_recheck_rom` re-runs `validate_rom_path` (lstat per component) and compares size, mode, mtime_ns,
st_dev and st_ino immediately before every `create_argv`; a change raises `rom-modified` (exit 3), a swapped
symlink raises `rom-not-authorized`. `stat_rom` now records dev/ino (not written to receipts; `_rom_summary`
picks fixed keys). Tests: swap-to-symlink and touched-mtime before the first create, no create issued; identity
comparison covers ino, dev, mode. Requires human verification.

### WR-04: Container removal guarded like images
**Files:** `tests/gates/phase44_container.py`, `tests/gates/test_phase44_container.py`
**Commit:** b05ef01
**Fix:** `cleanup_resources` requires `NAME_RE` and the `gamebloke.task` label from `docker inspect` before a
container is eligible for `rm -f`; otherwise `cleanup-foreign-name`. Test with a shaped-but-unlabelled and a
prefix-only foreign container: refused, no `rm` issued.

### WR-05: Malformed observations refuse with exit 2
**Files:** `tests/gates/phase44_trace.py`, `tests/gates/test_phase44_container.py`
**Commit:** 89f4ed8
**Fix:** `main()` converts KeyError/TypeError/ValueError/AttributeError/IndexError into
`refused: observation-malformed` (exit 2) for the commands that read an observation (render-record,
render-options, check-observation, finalize-observation, needs-driver) only; other commands still raise.
Test deletes each attempt key and corrupts shapes; asserts exit 2, no traceback, no host path. Confirmed the
test fails without the fix. `needs-driver` is a classifier and may tolerate some shapes (test allows exit 0).

### WR-06: Deterministic locator for tracked 44 records
**Files:** `tests/gates/test_phase44_trace.py`
**Commit:** df0c91b
**Fix:** One `locate_tracked`: phase directory path first, then a single distinct copy under any
`<phase dir>/` (identical archived copies tolerated, differing copies or none fail), as in Phase 43. Strays
outside a Phase 44 directory are ignored. Tests for primary, archive, twin, differing and stray cases, plus the
real tree.

### IN-02: `--pull never`
**Files:** `tests/gates/phase44_container.py`, `tests/gates/phase44_docker_stub.py`, `tests/gates/test_phase44_container.py`
**Commit:** b05ef01
**Fix:** `docker create --help` lists `--pull string`, so `--pull never` was added after `--name` and pinned in
the invariant-elements test; the stub accepts the option.

### IN-03: Extra SecurityOpt entries refused
**Files:** `tests/gates/phase44_container.py`, `tests/gates/test_phase44_container.py`
**Commit:** b05ef01
**Fix:** `check_inspect` returns `inspect-secopt` for any entry other than `no-new-privileges[:true]`; two new
mutation cases.

Note: WR-01/WR-02 and WR-03/WR-04/IN-02/IN-03 share commits because they touch the same functions and tests.

---

_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
