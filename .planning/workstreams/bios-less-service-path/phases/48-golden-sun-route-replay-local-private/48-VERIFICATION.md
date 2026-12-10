---
phase: 48-golden-sun-route-replay-local-private
verified: 2026-12-10T00:52:56Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - ".planning/workstreams/bios-less-service-path/phases/48-golden-sun-route-replay-local-private/48-01-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/48-golden-sun-route-replay-local-private/48-01-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/48-golden-sun-route-replay-local-private/48-REPLAY.md"
  - "tests/ci_gates.cmake"
  - "tests/gates/phase48_replay.py"
  - "tests/gates/test_phase48_replay.py"
  - "tests/inventory/ci.txt"
  - "tests/inventory/hygiene.txt"
covered_digest: "v4:sha256:797f5c971e1ae59003a9e5a7bda6071a49fa931af1125edb6819e8b7bfb10ead"
behavior_unverified: 0
overrides_applied: 0
prohibitions_verified: 4
---

# Phase 48: Golden Sun Route Replay (local/private) Verification Report

**Phase Goal:** A local, fresh-state, timed-input Golden Sun replay under `agb-hle` advances past the SWI 0x0B stop and records loader admission, guest stop reason, valid-frame status, save access, and presentation separately, naming the next stop.
**Verified:** 2026-12-10T00:52:56Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | The owner-authorized file is admitted under `agb-hle` from fresh state with a zero-event timed input script and the replay advances past the prior SWI 0x0B stop at PC 0x08006864; the result reports `fixture.ran` true, `bios_provider` `hle:cpuset`, input kind `script`, `status` `GUEST_STOP`, and cycles greater than 34,935. | ✓ VERIFIED | Independent verifier re-run of the recorded local command (fresh invocation, current native build, same host) reproduced `GUEST_STOP`, `no-bios-irq`, `hle:cpuset`, `script`, rom-only cart, 198,573 cycles (> 34,935), and a single exception trace record at a later PC. The prior stop (PC 0x08006864, 34,935 cycles) is recorded in the Phase 44 trace; the tracked record matches the ignored private evidence field-by-field. |
| 2 | The tracked `48-REPLAY.md` records the file name, `agb-hle` profile, `hle:cpuset` provider, build commit, host/toolchain, loader admission, next stop reason/termination/PC/cycles, frame state, save access, and presentation as separate fields, and names the next stop. | ✓ VERIFIED | Ordered frontmatter carries every field as its own key; body table separates loader admission, guest stop, valid-frame status, save access, and presentation. `build_commit` is a real 40-hex commit, host/toolchain match the current host exactly, and the record names `no-bios-irq` at PC 0x08006866 after 198,573 cycles. |
| 3 | The next stop is named and recorded; it falls outside the implemented HLE subset, and the record stops there without inference or a playability claim. | ✓ VERIFIED | The HLE service contract contains only the `cpuset` service (SWI 0x0B); no IRQ service exists, so `no-bios-irq` is outside the subset. The record explicitly states it stops there without inference and makes no playability/compatibility/accuracy/presentation claim and no Nintendo BIOS equivalence claim. |
| 4 | The replay stays local and private: the tracked record contains no 64-hex digest, private-root or home path, BIOS filename, save filename, or binary content, and the ROM SHA-256 stays only in ignored private evidence. | ✓ VERIFIED | The hermetic gate returns `phase48-replay ok` (exit 0); an independent scan of the tracked record finds no forbidden pattern; no file under the ignored private root is tracked; a scan of every tracked file for the private ROM/input digests returns zero matches. The gate's forbidden patterns cover 64-hex digests (including split across whitespace), private-root and home paths (Unix/macOS/Linux/Windows), BIOS and save filenames, and binary/control content. |
| 5 | `gates.phase48.replay.unit` passes on the real record and fails on each mutated control (missing field, digest, private path, home path, BIOS filename, save filename, binary content, non-advancing cycles, malformed stop token, present digest). | ✓ VERIFIED | `python3 -B -m unittest -v test_phase48_replay` runs 31 tests, all OK, including every named negative control and stderr-redaction control. `ctest --test-dir build/ci -R '^gates\.phase48\.replay\.unit$'` reports 1/1 passed. |

**Score:** 5/5 truths verified (0 present, behavior-unverified)

### Prohibitions

| # | Prohibition | Status | Evidence |
|---|-------------|--------|----------|
| 1 | The tracked record MUST NOT include the ROM SHA-256, any 64-hex digest, private/home paths, BIOS file/byte references, save-file references, or binary content. | ✓ HOLDS | Gate passes and independent scan is clean; the ROM SHA-256 appears in no tracked file. |
| 2 | The replay MUST NOT use a save file, a BIOS image, or private content in public CI; it is rom-only, local/private, headless. | ✓ HOLDS | Re-run reports `cart.kind` rom-only, `bios_provider` `hle:cpuset`, presentation not observed; public CI registers only the hermetic text gate, not the replay. |
| 3 | The record MUST NOT claim playability, compatibility, accuracy, real-time behavior, presentation, or Nintendo BIOS equivalence. | ✓ HOLDS | The record explicitly disclaims all of these; the gate pins the no-claim phrase. |
| 4 | The Phase 48 gate and record MUST NOT alter, weaken, or re-pin the existing `agb` v16 profile or its evidence. | ✓ HOLDS | `profiles/agb.json` and `profiles/agb-hle.json` are byte-identical across the phase's commits; no evidence/profile file was touched; the `tests/ci_gates.cmake` change is additive only. |

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `48-REPLAY.md` | Tracked, sanitized replay record | ✓ VERIFIED | Exists, substantive (ordered frontmatter + observation table), wired into the gate, data transcribed from ignored private evidence. |
| `tests/gates/phase48_replay.py` | Hermetic record validator | ✓ VERIFIED | Exists, substantive, wired to the record via `DEFAULT_REPLAY_PATH` and registered in ctest. |
| `tests/gates/test_phase48_replay.py` | Validator unit tests and negative controls | ✓ VERIFIED | 31 tests, all active and passing. |
| `tests/ci_gates.cmake` | ci-lane gate registration | ✓ VERIFIED | `gates.phase48.replay.unit` registered in the `ci OR hygiene` block. |
| `tests/inventory/ci.txt` | Sorted ci inventory row | ✓ VERIFIED | Row present; file sorted; configure-time inventory compare passes. |
| `tests/inventory/hygiene.txt` | Sorted hygiene inventory row | ✓ VERIFIED | Row present; file sorted; hygiene preset label filter selects `records`. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| Ignored private evidence | `48-REPLAY.md` | Executor transcription of stop/cycle/frame fields with digests omitted | ✓ WIRED | Every recorded field matches the ignored private evidence exactly (programmatic comparison of status, reason, termination, provider, input kind, cycles, frame state/reason, and next-stop PC). |
| `48-REPLAY.md` | `tests/gates/phase48_replay.py` | `DEFAULT_REPLAY_PATH` + `check_replay` | ✓ WIRED | Gate CLI exits 0 on the real record; the unit suite reads the real record and asserts zero findings. |
| `tests/gates/phase48_replay.py` | `tests/ci_gates.cmake` | `gbl_add_test` runs the unittest module | ✓ WIRED | `ctest -R '^gates\.phase48\.replay\.unit$'` passes 1/1. |
| `tests/ci_gates.cmake` | `tests/inventory/ci.txt` | Configure-time inventory compare | ✓ WIRED | `cmake --preset ci` configures successfully with the new row. |

*Note:* `gsd query verify.key-links` reported all four links unverified because its heuristic looks for a literal target path string in the source; these links are module-name and path-constructed indirections by design (the record deliberately omits the private path). Each was verified by execution above, so the heuristic result is a false negative, not a broken link.

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `48-REPLAY.md` | stop reason, termination, next-stop PC/cycles, frame state | Ignored private replay result and exception trace (reproduced by an independent re-run) | Yes | ✓ FLOWING |
| `48-REPLAY.md` | save access, presentation | Run configuration (rom-only, headless) recorded as observations | Yes | ✓ FLOWING |
| `tests/gates/phase48_replay.py` | record text | Reads the tracked record from disk | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Local replay advances past the prior stop and names the next stop | Recorded local command re-run into a temporary directory | `GUEST_STOP`, `no-bios-irq`, 198,573 cycles, later PC, frame `valid`/`none` | ✓ PASS |
| Gate accepts the real record | `python3 -B tests/gates/phase48_replay.py` | `phase48-replay ok`, exit 0 | ✓ PASS |
| Gate unit suite (real + negative controls) | `python3 -B -m unittest -v test_phase48_replay` | 31 tests, OK | ✓ PASS |
| Registered ctest gate | `ctest --test-dir build/ci -R '^gates\.phase48\.replay\.unit$'` | 1/1 passed | ✓ PASS |
| Configure-time inventory compare | `cmake --preset ci` | Configure/generate succeeded | ✓ PASS |

### Probe Execution

No probes are declared or implied by the phase plan or record; Step 7c is not applicable.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| HLE-09 | 48-01 | A local, fresh-state, timed-input Golden Sun replay under `agb-hle` records loader admission, guest stop reason, valid-frame status, save access, and presentation separately, and names the next stop. | ✓ SATISFIED | Reproduced replay, tracked sanitized record with all fields, and a passing hermetic gate. No orphaned requirements map to Phase 48. |

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|-----------|-----------|--------|---------|----------|-----------------|---------|
| `tests/gates/test_phase48_replay.py` | HLE-09 | 31 | 0 | 0 | Value (specific findings asserted per mutation) | PASS |

**Disabled tests on requirements:** 0 → no blocker
**Circular patterns detected:** 0 → no blocker (tests mutate a copy of the real record; expected findings are pinned rules, not outputs generated by the system under test)
**Insufficient assertions:** 0

### Decision Coverage

No trackable decisions in `48-CONTEXT.md` (decision-coverage gate skipped; total 0, honored 0, not honored 0). The recorded decisions are prose implementation choices already reflected in the plan, record, and gate.

### Anti-Patterns Found

None. No `TBD`/`FIXME`/`XXX`/`TODO`/`HACK`/`PLACEHOLDER` markers, no empty implementations, and no stub patterns in the phase files.

### Human Verification Required

N/A — all acceptance criteria were verified programmatically, including an independent re-run of the local replay. The phase is a local/private evidence-and-gate phase with no user-facing element; the replay was executed by the verifier rather than deferred.

### Gaps Summary

No gaps. The phase goal is achieved: the replay advanced past the Phase 44 SWI 0x0B stop to `no-bios-irq` at PC 0x08006866 after 198,573 cycles, the tracked record separates every required observation and omits all private content, and the hermetic ci+hygiene gate passes on the real record and fails on every mutated control. The named next stop is outside the implemented `cpuset` HLE subset, and the record correctly stops there without inference.

---

_Verified: 2026-12-10T00:52:56Z_
_Verifier: Claude (gsd-verifier)_
