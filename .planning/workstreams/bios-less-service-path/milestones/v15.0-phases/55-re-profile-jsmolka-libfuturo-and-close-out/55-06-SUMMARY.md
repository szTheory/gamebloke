---
phase: 55-re-profile-jsmolka-libfuturo-and-close-out
plan: 06
subsystem: evidence
tags: [close-out, evidence-ceiling, docs, requirements, roadmap, state, diagnostics]

# Dependency graph
requires:
  - phase: 55-01
    provides: "55-REPROFILE.md measured post-fix characterization"
  - phase: 55-02
    provides: "55-JSMOLKA.md source-bound pass-count table"
  - phase: 55-04
    provides: "55-LIBFUTURO.md validated RGB24 prototype record"
  - phase: 55-05
    provides: "docs/v15.0-evidence-ceiling.md and gates.phase55.evidence.unit"
provides:
  - "docs/verification.md ## Libfuturo RGB24 prototype section"
  - "v15.0 evidence-ceiling cross-links in docs/evidence-contract.md and docs/profile-agb-hle.md"
  - "55-CLOSE-OUT.md with ci, hygiene, diagnostics, tag/release, and preserved-evidence results"
  - "REQUIREMENTS.md, ROADMAP.md, and STATE.md reflecting only evidenced completion with HLE-25 open"
affects: ["v15.0 milestone audit"]

# Actuals (#2632)
actuals:
  tokens: 4587
  tasks: 2
  commits: 3
  plan_head_before: d8acaabf3db9fc59c04522a13888a5289abcb6bd
  plan_head_after: 18d3f487f8d9e0ee4aa0ff603741366bd056a939

tech-stack:
  added: []
  patterns:
    - "Close-out records exact command results and refuses to call a skip a pass"
    - "State updates mark only lanes with recorded evidence and keep open gates visible"

key-files:
  created:
    - .planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-CLOSE-OUT.md
  modified:
    - docs/verification.md
    - docs/evidence-contract.md
    - docs/profile-agb-hle.md
    - tests/gates/test_phase43_profile.py
    - .planning/workstreams/bios-less-service-path/REQUIREMENTS.md
    - .planning/workstreams/bios-less-service-path/ROADMAP.md
    - .planning/workstreams/bios-less-service-path/STATE.md

key-decisions:
  - "The close-out states the exact v15.0 ceiling, keeps the agb v16 evidence, and makes no milestone-complete claim while HLE-25 is open."
  - "Diagnostics is recorded as a true pass because the pinned ARM toolchain receipt is present, not as a skip."
  - "The Phase 43 docs gate's exact-heading list now includes the Phase 55 dated-capture subsection; the ordered-set and deleted-heading refusals still apply."
  - "The Phase 54 replay values are transcribed exactly and its commercial-title filename stays an open policy question; 54-REPLAY.md is unmodified."

patterns-established:
  - "Close-out frontmatter order follows the v14 precedent: schema, phase, date, branch, commit, ci/hygiene/diagnostics commits, results, agb pin, tags, releases, owner_gates."

requirements-completed: [HLE-30]

coverage:
  - id: D1
    description: "docs/verification.md reports the libfuturo RGB24 prototype with its counters, owned-synthetic controls, local run commands, and no-claim paragraph; both HLE docs cross-link the v15.0 ceiling."
    requirement: HLE-30
    verification:
      - kind: unit
        ref: "python3 -B tests/gates/phase55_evidence.py --docs docs/verification.md"
        status: pass
      - kind: integration
        ref: "grep block check on ## Libfuturo RGB24 prototype and both v15.0-evidence-ceiling.md links"
        status: pass
    human_judgment: false
  - id: D2
    description: "55-CLOSE-OUT.md records the ci, hygiene, diagnostics, tag/release, preserved-evidence, Phase 54 replay, and open-gate state; REQUIREMENTS/ROADMAP/STATE reflect only evidenced completion."
    requirement: HLE-30
    verification:
      - kind: integration
        ref: "cmake --workflow --preset ci (1338, 100% passed, 1 allowed skip)"
        status: pass
      - kind: integration
        ref: "cmake --workflow --preset hygiene (85, 100% passed, 1 allowed skip)"
        status: pass
      - kind: integration
        ref: "cmake --workflow --preset diagnostics (797/797 passed, 0 skipped)"
        status: pass
    human_judgment: false

duration: 21min
completed: 2026-12-10
status: complete
---

# Phase 55 Plan 06: v15.0 Close-out Summary

**The v15.0 evidence ceiling is published with the libfuturo RGB24 report and cross-links, and the close-out records green ci/hygiene/diagnostics results, the unchanged `agb` v16 pin, no tag or release, and HLE-25 still `blocking-human`.**

## Performance

- **Duration:** ~21 min
- **Started:** 2026-12-10T21:22:39Z
- **Completed:** 2026-12-10T21:43:20Z
- **Tasks:** 2
- **Files modified:** 8 (1 created, 7 modified)

## Accomplishments

- Added `## Libfuturo RGB24 prototype` to `docs/verification.md` with the conversion counters (BGR555LE source at stride 480, RGB24 destination at stride 720 and extent 115,200, the row-1 and mid-value literals), the owned-synthetic controls, the local run commands, and the exact no-claim paragraph.
- Added the v15.0 evidence-ceiling cross-link to `docs/evidence-contract.md` and `docs/profile-agb-hle.md` while keeping both v14 sentences unchanged.
- Wrote `55-CLOSE-OUT.md` with the ci result (1338 scheduled, 100% passed, one allowed skip), hygiene (85, 100% passed, one allowed skip), diagnostics (797/797, 0 skipped), the four tag/release checks, the preserved `agb` v16 pin, the exact Phase 54 replay values, and the open owner gates.
- Ticked Phase 55 and its six plans in `ROADMAP.md` without closing the v15.0 milestone; set `STATE.md` to the completed phase with the Phase 54 deferred-verification row and the HLE-25 `blocking-human` gate.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add the libfuturo prototype report and the v15 ceiling cross-links** - `7e7e2254` (docs)
2. **[Rule 3 deviation] Accept the dated-capture subsection in the Phase 43 docs gate** - `3a3c4d74` (fix)
3. **Task 2: Record the close-out and update requirements, roadmap, and state** - `18d3f487` (docs)

**Plan metadata:** pending (docs: complete plan)

## Files Created/Modified

- `docs/verification.md` - `## Libfuturo RGB24 prototype` section modeled on the session-report sections.
- `docs/evidence-contract.md` - v15.0 ceiling cross-link after the v14 sentence.
- `docs/profile-agb-hle.md` - v15.0 ceiling cross-link after the v14 sentence.
- `tests/gates/test_phase43_profile.py` - `HEADINGS` now includes `Dated capture (Phase 55)`.
- `55-CLOSE-OUT.md` - the v15.0 close-out record.
- `REQUIREMENTS.md` - footer updated; HLE-27..30 remain Complete and HLE-25 remains Pending `blocking-human`.
- `ROADMAP.md` - Phase 55 ticked, six plan rows, progress row Complete; milestone left in progress.
- `STATE.md` - phase 55 complete, progress counts, HLE-25 blocker, and owner next steps.

## Decisions Made

- The close-out records the dedicated ci/hygiene/diagnostics runs and keeps their exact counts; diagnostics is a true pass because the toolchain receipt is present.
- `REQUIREMENTS.md` already carried HLE-27..30 Complete from plan 55-05; this plan checked each against its lane record and updated only the footer. HLE-25 stays `[ ]` and `Pending`.
- The Phase 54 replay record is referenced, not modified: `HARNESS_FAIL`/`cpu-time-refused` at `759,909` cycles, no recorded next stop, a valid frame at epoch 2, presentation not observed. Its commercial-title filename is an open policy question.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The Phase 43 docs gate rejected the new dated-capture subsection**
- **Found during:** Task 2 (first `cmake --workflow --preset ci`)
- **Issue:** Plan 55-01 added `### Dated capture (Phase 55)` under `## In-game profile`, so `gates.phase43.profile.unit` refused the real section with `docs-heading` (it requires exactly its six known subsections). The ci lane had been red since `cae1416c`; plan 55-01 had only run targeted checks.
- **Fix:** Added `Dated capture (Phase 55)` to `DocsTests.HEADINGS`; the ordered-set and deleted-heading refusals still apply and all 17 docs tests pass.
- **Files modified:** `tests/gates/test_phase43_profile.py`
- **Verification:** `python3 -B -m unittest -v test_phase43_profile.DocsTests` (17/17); full `cmake --workflow --preset ci` (1338, 100% passed); `cmake --workflow --preset diagnostics` (797/797).
- **Committed in:** `3a3c4d74`

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** The fix restores the required green ci lane and changes only the gate's expected heading list; no product behavior changed.

## Issues Encountered

- The first ci run stopped at test 89 because the preset uses stop-on-failure; after the gate fix the full 1338 ran green.

## Known Stubs

None.

## Threat Flags

None. No new network endpoint, auth path, file access pattern, or schema change was introduced; the changes are documentation, a test heading list, and planning state.

## Next Phase Readiness

- HLE-30 is satisfied: the docs and close-out state the exact evidence ceiling, keep the `agb` v16 evidence, and claim no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation.
- The milestone is ready for `/gsd-audit-milestone`, not declared complete: HLE-25 remains `blocking-human`, and Phase 54 stays `verification_deferred_human` until `/gsd-verify-work 54` passes.
- No tag, release, publication, or libfuturo extension-request filing was made; `profiles/agb.json` is unchanged at the v16 pin.

---

## Self-Check: PASSED

- `55-CLOSE-OUT.md`, `docs/verification.md`, `docs/evidence-contract.md`, and `docs/profile-agb-hle.md` exist.
- Task commits `7e7e2254`, `3a3c4d74`, and `18d3f487` are ancestors of HEAD.
- `python3 -B tests/gates/phase55_evidence.py` prints `phase55-evidence ok`.
- `git tag --list 'v15*'` is empty and `shasum -a 256 profiles/agb.json` matches the v16 pin.

---
*Phase: 55-re-profile-jsmolka-libfuturo-and-close-out*
*Completed: 2026-12-10*
