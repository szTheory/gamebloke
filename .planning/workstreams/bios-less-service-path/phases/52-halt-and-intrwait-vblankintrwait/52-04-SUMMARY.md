---
phase: 52-halt-and-intrwait-vblankintrwait
plan: 04
subsystem: cpu-hle
tags: [gba, arm7tdmi, hle, swi, halt, intrwait, vblankintrwait, contract, profile, evidence-ceiling]

# Dependency graph
requires:
  - phase: 52-halt-and-intrwait-vblankintrwait
    plan: 01
    provides: the Halt planner/executor through per-service dispatch
  - phase: 52-halt-and-intrwait-vblankintrwait
    plan: 02
    provides: the IntrWait/VBlankIntrWait flag-word wait and bounded timeout
  - phase: 52-halt-and-intrwait-vblankintrwait
    plan: 03
    provides: wait-state determinism and the pinned parity planner mapping
provides:
  - implemented return text for halt, intrwait, and vblankintrwait in the closed contract
  - cpufastset retained as the only registered-but-unimplemented service
  - profile narrative naming the implemented wait services and their CPSR.I/IE/IME/flag-word/bounded-timeout policy
affects: [53, 54, 55]

# Actuals (#2632) — chars/4 over the realized diff (estimate was 22000 tokens)
actuals:
  tokens: 1128
  tasks: 2
  commits: 2
  plan_head_before: cef5df28dad9b731a8beb7b56cab26f4cb3979d8
  plan_head_after: 04bc26c22bdadca22100cfd821bdbcaa497c9187

tech-stack:
  added: []
  patterns:
    - "The contract return text and the profile narrative describe the same implemented behavior and the same unchanged evidence ceiling"
    - "The contract keeps prose-only return fields unpinned by CMake; the parity and evidence gates validate identity, encodings, and registration instead"

key-files:
  created: []
  modified:
    - contracts/hle-services.json
    - docs/profile-agb-hle.md

key-decisions:
  - "Contract return text records only the implemented wait behavior; the evidence ceiling, identity basis, identity sources, encodings, kind, and SWI numbers are unchanged"
  - "The profile narrative keeps the six-token provider list and the pinned BIOS boot state table, naming cpufastset as the sole remaining registered-but-unimplemented service"

patterns-established:
  - "A newly implemented service updates its contract return prose and the profile narrative together while preserving every existing non-claim"

requirements-completed: [HLE-18, HLE-19, HLE-20]

coverage:
  - id: D1
    description: "The contract return text for halt, intrwait, and vblankintrwait describes the implemented wait behavior and no longer says registered-but-not-implemented, while the evidence ceiling and cpufastset status are unchanged"
    requirement: HLE-18
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R 'hle\\.lint|gates\\.hle\\.parity\\.unit|gates\\.hle\\.evidence\\.unit'"
        status: pass
      - kind: other
        ref: "grep 'does not model HALTCNT'; grep 'clears the matched bits on return'; grep 'VBlankIntrWait is IntrWait(1, 1)'; region-scoped old-text greps return 0"
        status: pass
    human_judgment: false
  - id: D2
    description: "The profile narrative names Halt, IntrWait, and VBlankIntrWait as implemented, records the CPSR.I/IE/IME/flag-word/bounded-timeout policy, and names cpufastset as the remaining unimplemented service without adding a new claim"
    requirement: HLE-19
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R 'profile\\.lint\\.agb-hle|gates\\.hle\\.evidence\\.unit'"
        status: pass
      - kind: other
        ref: "grep 'Halt, IntrWait, and VBlankIntrWait'; grep 'cpufastset is the remaining registered-but-unimplemented service'; grep 'wait on the 16-bit flag word at 0x03007FF8'; BIOS provider section has no old remaining-names sentence"
        status: pass
    human_judgment: false

duration: 10 min
completed: 2026-12-10
status: complete
---

# Phase 52 Plan 04: Contract and Profile Wait-Service Narrative Summary

**The closed contract now records Halt, IntrWait, and VBlankIntrWait as implemented wait services with their CPSR.I/IE/IME/flag-word/bounded-timeout semantics, and the `agb-hle` narrative names them implemented with `cpufastset` as the sole remaining registered-but-unimplemented service, while every evidence-ceiling and non-claim stays unchanged.**

## Performance

- **Duration:** 10 min
- **Started:** 2026-12-10T12:39:13Z
- **Completed:** 2026-12-10T12:50:08Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- Replaced the halt, intrwait, and vblankintrwait contract return text with the implemented behavior: HALTED mapping and `(IE AND IF)` wake, preserved `CPSR.I`, forced `IME=1`, the 16-bit flag word at `0x03007FF8`, matched-bit clearing, and the bounded cycle-budget timeout.
- Left the schema, name, kind, SWI, encodings, identity basis, identity sources, and evidence ceiling unchanged; cpufastset remains the only registered-but-unimplemented entry.
- Rewrote the BIOS provider paragraph so the implemented sentence names ARM/Thumb SWI dispatch, `hle:cpuset` copy/fill, the `hle:irq` trampoline, and the three wait services, with cpufastset taking the named `hle-service-not-implemented` stop.
- Added a wait-services paragraph recording the project-selected, specification-based behavior without adding a compatibility, accuracy, playability, real-time, or presentation claim.

## Task Commits

Each task was committed atomically:

1. **Task 1: Contract return text for the wait services** - `196ea7f4` (docs)
2. **Task 2: Profile narrative for the implemented waits** - `04bc26c2` (docs)

**Plan metadata:** see the final docs commit.

## Files Created/Modified
- `contracts/hle-services.json` - implemented return text for halt, intrwait, and vblankintrwait; cpufastset and all evidence ceilings unchanged.
- `docs/profile-agb-hle.md` - implemented-services provider paragraph plus the wait-services paragraph; provider list, boot-state table, and evidence-ceiling reference unchanged.
- `.planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/deferred-items.md` - pre-existing `hygiene.tree` findings (see Issues Encountered).

## Decisions Made
- The contract records only implemented behavior; the evidence ceiling stays "secondary-source-qualified identity; specification-based semantics; no Nintendo BIOS equivalence".
- The narrative keeps the six-token provider list and the pinned `## BIOS boot state` table untouched, changing only the provider prose and adding the wait paragraph.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

**Canonical lane blocked by a pre-existing `hygiene.tree` failure.** `cmake --workflow --preset ci` fails at `hygiene.tree` (test #292) on two absolute home paths in planning artifacts this plan did not change:
- `.planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-VERIFICATION.md:57`
- `.planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-PATTERNS.md:7`

Both lines are byte-identical at the plan base `cef5df28`, and plan 52-04 changed neither file. Per the executor scope boundary the pre-existing failure was not fixed; it is recorded in `deferred-items.md`. With `hygiene.tree` excluded, the only remaining failure is `inventory.junit`, which is the post-step consequence of the same failed canonical junit (it reports the excluded test as missing/failed); every other test passed. The plan's focused gates all pass.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Phase 52 is complete: all four plans are summarized and the contract and profile describe the implemented wait services.
- Phase 53 (CpuFastSet and runner/result/evidence integration) can proceed; cpufastset remains the single unimplemented service it must implement.
- Open issue: the canonical lane stays red until the pre-existing `hygiene.tree` home-path findings in the two planning artifacts are corrected.

---
*Phase: 52-halt-and-intrwait-vblankintrwait*
*Completed: 2026-12-10*

## Self-Check: PASSED
