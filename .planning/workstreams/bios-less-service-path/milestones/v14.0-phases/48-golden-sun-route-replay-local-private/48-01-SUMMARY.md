---
phase: 48-golden-sun-route-replay-local-private
plan: 01
subsystem: testing
tags: [replay, golden-sun, agb-hle, hle-cpuset, privacy-gate, python, cmake, local-private]

# Dependency graph
requires:
  - phase: 44-golden-sun-stop-attribution
    provides: the no-bios-swi stop at PC 0x08006864 after 34,935 cycles that this replay advances past
  - phase: 46-hle-dispatch-and-cpuset
    provides: the hle:cpuset service path used by the agb-hle profile
provides:
  - one local/private agb-hle replay that advanced past the Phase 44 stop to no-bios-irq at 198,573 cycles
  - tracked sanitized 48-REPLAY.md with no ROM digest, private path, BIOS/save filename or binary content
  - hermetic gates.phase48.replay.unit that refuses privacy and overclaim mutations
affects: [49 evidence ceiling, Golden Sun commercial-route follow-up]

actuals:
  tokens: 4241
  tasks: 2
  commits: 1
  plan_head_before: 129d7cebe1a8ca2503be3e9d1fbb19dbc8658321
  plan_head_after: 149ce3cdbbcd65efe7469150e33b521ea7dab181

tech-stack:
  added: []
  patterns: [hermetic ordered-frontmatter record gate, private-evidence-to-tracked-record sanitization]

key-files:
  created:
    - .planning/workstreams/bios-less-service-path/phases/48-golden-sun-route-replay-local-private/48-REPLAY.md
    - tests/gates/phase48_replay.py
    - tests/gates/test_phase48_replay.py
  modified:
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt

key-decisions:
  - "The next stop is no-bios-irq at PC 0x08006866 after 198,573 cycles; it is outside the implemented cpuset HLE subset, so the record stops there without inference."
  - "The tracked record omits the ROM SHA-256 and input digest; they stay only in ignored private evidence."
  - "The gate is ci-lane only and hermetic over the tracked record; it refuses 64-hex digests, private/home paths, BIOS/save filenames, binary content, non-advancing cycles and a prior-stop PC."

patterns-established:
  - "Sanitized commercial-route record: transcribe only stop/cycle/frame fields from ignored evidence and pin required phrases plus forbidden content."
  - "Negative-control unit tests mutate a temp copy of the real tracked record for each refusal class."

requirements-completed: [HLE-09]

coverage:
  - id: D1
    description: "A fresh-state zero-event timed-input agb-hle replay of the owner-authorized file advances past the Phase 44 SWI 0x0B stop and names the next stop."
    requirement: HLE-09
    verification:
      - kind: manual_procedural
        ref: "build/ci/gamebloke-run --rom <owner ROM> --profile profiles/agb-hle.json --cycles 33707520 --input-script <zero-byte> --trace-mask 4 --trace-capacity 65536 --trace-output <private trace>; result.json status=GUEST_STOP, fixture.ran=true, claim.bios_provider=hle:cpuset, claim.input_timeline.kind=script, time.cycles=198573 (>34935), reason/termination=no-bios-irq, next stop PC=0x08006866"
        status: pass
    human_judgment: false
  - id: D2
    description: "Tracked 48-REPLAY.md preserves the result with no private content, and gates.phase48.replay.unit fails on each privacy or overclaim mutation."
    requirement: HLE-09
    verification:
      - kind: unit
        ref: "tests/gates/test_phase48_replay.py#ReplayRecordTests (19 tests)"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^gates\\.phase48\\.replay\\.unit$'"
        status: pass
    human_judgment: false

duration: 3min
completed: 2026-12-10
status: complete
---

# Phase 48 Plan 01: Golden Sun Route Replay (local/private) Summary

**One local/private `agb-hle` replay advanced past the Phase 44 Thumb SWI 0x0B stop to `no-bios-irq` at 198,573 cycles, preserved in a sanitized tracked record and a hermetic ci gate that refuses digests, private paths and overclaims.**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-10T00:21:46Z
- **Completed:** 2026-12-10T00:24:02Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Ran the locked native `build/ci/gamebloke-run` command with `--profile profiles/agb-hle.json`, a zero-byte timed input script, `--trace-mask 4`, and ignored `private/phase48-golden-sun/` evidence. The result is `status=GUEST_STOP`, `fixture.ran=true`, `claim.bios_provider=hle:cpuset`, `claim.input_timeline.kind=script`, `time.cycles=198573` (past 34,935), `reason`/`termination` `no-bios-irq`, frame `valid`, and a later exception record at PC `0x08006866`.
- Wrote the tracked, sanitized `48-REPLAY.md` with ordered frontmatter and separate loader-admission, guest-stop, valid-frame, save-access and presentation fields, `rom_digest: omitted`, and the "one build/host" ceiling.
- Added `tests/gates/phase48_replay.py` and `test_phase48_replay.py` (19 tests) and registered `gates.phase48.replay.unit` in the ci lane with its sorted inventory row.

## Task Commits

1. **Task 1: End-to-end local agb-hle Golden Sun replay past the Phase 44 stop** - no tracked commit (all outputs are ignored `private/phase48-golden-sun/` evidence; `git status` confirmed no tracked private change).
2. **Task 2: Tracked 48-REPLAY.md record and hermetic gates.phase48.replay.unit** - `149ce3cd` (test)

**Plan metadata:** pending (docs: complete plan)

## Files Created/Modified

- `.planning/workstreams/bios-less-service-path/phases/48-golden-sun-route-replay-local-private/48-REPLAY.md` - sanitized replay record
- `tests/gates/phase48_replay.py` - hermetic record validator
- `tests/gates/test_phase48_replay.py` - validator unit tests and negative controls
- `tests/ci_gates.cmake` - `gates.phase48.replay.unit` registration in the ci block
- `tests/inventory/ci.txt` - sorted `gates.phase48.replay.unit gate,records,unit` row

## Decisions Made

- The replay reached `no-bios-irq` at PC `0x08006866`, outside the implemented `cpuset` HLE subset. Per the plan, the record names that stop and stops there without a playability or compatibility inference.
- The next stop PC was taken from the trace's later exception record (`guest_cycle=198573 > 34935`, `instruction_address=0x08006866`), not `not-recorded`.
- The runner's exit code `1` is its documented "valid non-PASS result" code; the result JSON fields, not the exit code, carry the evidence.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- The tracer's only outputs are ignored private evidence, so it produced no tracked commit. Task 2's commit carries all tracked deliverables.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- HLE-09 evidence is complete locally: the HLE path is proven on the actual commercial route, and public CI carries only the sanitized record and its privacy/overclaim gate.
- The next stop (`no-bios-irq`) is outside the `cpuset` HLE subset; Phase 49's evidence-ceiling and any IRQ-service work should start from that named stop.
- No private content entered tracked files or public CI; `profiles/agb.json` is unchanged.

---
*Phase: 48-golden-sun-route-replay-local-private*
*Completed: 2026-12-10*

## Self-Check: PASSED
