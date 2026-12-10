---
phase: 54-visible-retroarch-session-and-golden-sun-replay
plan: 04
subsystem: docs/owner-session
tags: [retroarch, hle, owner-session, blocking-human, hermetic-gate, launcher, runbook]

# Dependency graph
requires:
  - phase: 54-visible-retroarch-session-and-golden-sun-replay
    plan: 02
    provides: "runtime gamebloke_hle option, mask/boot install and reset re-apply, frame-observation marker"
  - phase: 54-visible-retroarch-session-and-golden-sun-replay
    plan: 03
    provides: "owned-hle-input.gba, libretro_hle_session consumer, and the machine input proof"
provides:
  - "54-OWNER-SESSION.md gamebloke.phase54-owner-session/1 record template (status: blocking-human)"
  - "tests/gates/phase54_owner_session.py hermetic owner-record gate"
  - "gates.phase54.owner-session.unit registered in the ci+hygiene block and both inventories"
  - "scripts/play-hle-session-local.sh owner launcher with --check and --smoke"
  - "docs/phase54-owner-session-runbook.md owner runbook and evidence ceiling"
affects: [54-06-docs-and-registration]

# Actuals (#2632) — pairs with the plan's `estimate` on the same chars/4 scale.
actuals:
  tokens: 9190
  tasks: 2
  commits: 2

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "The owner record template is gated while unfilled so the plan can execute before the human run; status stays blocking-human until the owner fills every field"
    - "The launcher refuses when CI is set, detects LaunchServices denials, and treats the hle-option log marker as the authority that the adapter read agb-hle"

key-files:
  created:
    - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-OWNER-SESSION.md
    - tests/gates/phase54_owner_session.py
    - tests/gates/test_phase54_owner_session.py
    - scripts/play-hle-session-local.sh
    - docs/phase54-owner-session-runbook.md
  modified:
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt

key-decisions:
  - "The owner run remains a blocking-human gate: the record template is committed unfilled with status: blocking-human and every owner field left as <owner fills>."
  - "No presentation, playability, or real-time claim is made from the automated lane; HLE-25 stays open."
  - "The gate accepts the unfilled template and rejects any presentation/playability/real-time overclaim, 64-hex digest, private/home path, BIOS/save filename, or C0 control."
  - "Owner decision on the checkpoint: defer the permitted-host session; do not launch RetroArch and do not ask for an observation."

patterns-established:
  - "Deferred human gate: an owner checkpoint can be left blocking-human while the plan's machine-checkable artifacts land and downstream waves continue"

requirements-completed: []  # HLE-25 intentionally NOT complete — remains an open blocking-human gate

coverage:
  - id: D1
    description: "Owner record template plus the hermetic record gate, registered in the ci+hygiene block and both inventories; the unfilled blocking-human template passes"
    requirement: HLE-25
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^gates\\.phase54\\.owner-session\\.unit$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "Owner launcher (--check/--smoke, CI refusal, LaunchServices detection) and the owner runbook"
    requirement: HLE-25
    verification:
      - kind: integration
        ref: "sh scripts/play-hle-session-local.sh --check (exit 0, prints --config=/-L/--log-file=); CI=1 refusal (exit 2); sh -n clean"
        status: pass
    human_judgment: false
  - id: D3
    description: "Owner runs the permitted-host session and records a human-observed fresh frame and input response in 54-OWNER-SESSION.md"
    requirement: HLE-25
    verification: []
    human_judgment: true
    rationale: "Presentation and playability are subjective, authority-bearing judgments that require the owner on a permitted host. The managed host denies LaunchServices, so the agent must not launch or bypass it. Deferred by owner decision; the record template stays blocking-human."

metrics:
  duration: 6min
  started: "2026-12-10T18:04:29Z"
  completed: "2026-12-10T18:10:41Z"
  tasks: 2
  files: 8

status: complete
plan_head_before: 9835370285f3b504fbd5a8914da1b93a493842a7
plan_head_after: e23e8619467076683f4693bbdf9a24b56a4a20eb
commits: 2
---

# Phase 54 Plan 04: Owner Session Template, Gate, Launcher, and Runbook Summary

**A gated `gamebloke.phase54-owner-session/1` record template, a hermetic overclaim gate registered in ci+hygiene, and a save-denying owner launcher plus runbook — with the human-observed session deferred as a `blocking-human` gate**

## Performance

- **Duration:** 6 min
- **Started:** 2026-12-10T18:04:29Z
- **Completed:** 2026-12-10T18:10:41Z
- **Tasks:** 2 of 3 executed; Task 3 (owner-run session) intentionally deferred
- **Files changed:** 8

## Accomplishments

- `54-OWNER-SESSION.md` carries the ordered `gamebloke.phase54-owner-session/1` frontmatter with the fixed values (`status: blocking-human`, `host_policy: permitted-owner-macos`, `core_option: gamebloke_hle=agb-hle`, `fixture: owned-hle-input.gba`, `fixture_class: owned-synthetic`, `save_access: none-observed`, `presentation_claim: blocking-human`, `playability: not-claimed`, `real_time: not-claimed`, `claims: none`) and leaves the owner fields as `<owner fills>`.
- `tests/gates/phase54_owner_session.py` accepts the unfilled template and fails any record that claims presentation/playability/real time, carries a 64-hex digest (including a split digest), a private/home path, a BIOS or save filename, or a C0 control. `tests/gates/test_phase54_owner_session.py` proves each rejection with a specific finding substring.
- `gates.phase54.owner-session.unit` is registered in the shared ci+hygiene block of `tests/ci_gates.cmake` with labels `gate records unit`, and listed in both `tests/inventory/ci.txt` and `tests/inventory/hygiene.txt`.
- `scripts/play-hle-session-local.sh` copies the `play-playable0-local.sh` guard sequence, targets `build/hle-session`, writes an isolated config with task-local save/state/system/history/screenshot/remap/cache directories and a `core_options_path`, refuses when `CI` is set, detects `kLSNoLaunchPermissionErr`/`kLSNoExecutableErr`, and supports `--check` (no launch) and `--smoke` (bounded launch requiring the content-loaded, hle-option, and fresh frame-observation markers plus empty save/state directories).
- `docs/phase54-owner-session-runbook.md` documents the permitted-host build, `--check`, `--smoke`, both ways to select the option (isolated file and RetroArch UI fallback), the no-input vs held-input comparison, save denial, the exact record fields, and that presentation/playability remain `blocking-human`.

## Task Commits

1. **Task 1: Owner record template, hermetic gate, unit test, and ci+hygiene registration** - `6ea446fb` (feat)
2. **Task 2: Owner launcher and runbook** - `e23e8619` (feat)

**Task 3: Owner runs the permitted-host session and records the human observation** - intentionally deferred (`blocking-human`), no commit.

## Verification Evidence

- `ctest --test-dir build/ci -R '^gates\.phase54\.owner-session\.unit$' --output-on-failure` → `Passed` with the unfilled template.
- Gate registration present at `tests/ci_gates.cmake:91`; inventory rows at `tests/inventory/ci.txt:989` and `tests/inventory/hygiene.txt:50`.
- `sh -n scripts/play-hle-session-local.sh` → clean.
- `sh scripts/play-hle-session-local.sh --check` → exit 0, prints RetroArch, core, content, config, option-file path, and launch arguments containing `--config=`, `-L`, and `--log-file=`.
- `CI=1 sh scripts/play-hle-session-local.sh --check` → refused because `CI` is set (exit 2).
- `54-OWNER-SESSION.md` remains `status: blocking-human` with `<owner fills>` placeholders; no owner field was filled.

## Files Created/Modified

- `54-OWNER-SESSION.md` - ordered record template, fixed no-claim values, owner-fill placeholders
- `tests/gates/phase54_owner_session.py` - hermetic owner-record gate (ordered keys, fixed values, forbidden patterns, redaction)
- `tests/gates/test_phase54_owner_session.py` - unit tests for the unfilled template, `observed`, and every rejection
- `tests/ci_gates.cmake` - `gates.phase54.owner-session.unit` in the ci+hygiene block
- `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt` - sorted inventory rows
- `scripts/play-hle-session-local.sh` - owner launcher (`--check`, `--smoke`, interactive)
- `docs/phase54-owner-session-runbook.md` - owner runbook and evidence ceiling

## Decisions Made

- The owner run stays a `blocking-human` gate. The record template is committed unfilled; it is not an observation and makes no claim.
- No presentation, playability, or real-time claim is made from the automated lane. `HLE-25` remains open.
- The owner chose to defer the permitted-host session. The agent did not launch RetroArch and did not request an observation.

## Deviations from Plan

- **Task 3 deferred by owner decision.** The plan's third task is a `blocking-human` checkpoint. The owner chose to leave it open and continue. No owner field was filled and `status` remains `blocking-human`. This is a tracked deferral, not a failure, and is recorded as an open gate rather than an auto-fixed issue.
- No other deviations. Tasks 1 and 2 executed as planned.

## Issues Encountered

None.

## Threat Flags

None - no new network, auth, filesystem-write, or save/serialization surface. T-54-05 (blocking-human record with no overclaim, `claims: none`), T-54-13 (CI refusal, LaunchServices denial detection, no host-policy bypass), T-54-14 (task-local saves/states plus empty-directory check), and T-54-SC (no registry installs) are implemented as planned.

## Known Stubs

None. The `<owner fills>` placeholders in `54-OWNER-SESSION.md` are the intended deferred human-gate fields, not stubs; the gate accepts the unfilled template by design.

## Next Phase Readiness

- Plan 54-06 (docs and registration) can proceed against the new launcher, runbook, gate, and record template.
- `HLE-25` remains an open `blocking-human` gate: the owner must run the permitted-host session, fill the record, and set `status: observed` before the phase's human observation is claimed.

---

*Phase: 54-visible-retroarch-session-and-golden-sun-replay*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All eight changed/created files exist on disk.
- Task commits `6ea446fb` and `e23e8619` are ancestors of HEAD.
- `gates.phase54.owner-session.unit` passes with the unfilled `blocking-human` template.
- Task 3 is intentionally deferred as a `blocking-human` gate; `54-OWNER-SESSION.md` remains `status: blocking-human` and `HLE-25` is not marked complete.
