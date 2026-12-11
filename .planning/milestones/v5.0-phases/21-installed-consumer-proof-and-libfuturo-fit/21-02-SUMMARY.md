---
phase: "21"
plan: "02"
subsystem: testing
tags: [C17, CMake, CTest, installed-consumer, LibFuturo, proof, atomic-refusal]
requires:
  - phase: "20"
    provides: [versioned public API, bounded advancement, caller-owned output, documented refusal postconditions]
  - phase: "21-01"
    provides: [relocated installed consumer, local diagnostic, reproducible guest and media proof]
provides:
  - Failure-atomic refusal and retry proof for the installed public consumer
  - Four-dimension LibFuturo fit report bound to the normalized proof and inspected checkout
  - A local fit consistency gate with stale-proof and missing-dimension negative controls
affects: [phase-21-verification, future-api-adapter, dependency-decision]
actuals:
  tokens: 22151
  tasks: 2
  commits: 2
plan_head_before: ae3c7818d7a5222dfba56fdb2bcc09e5a4078bb5
plan_head_after: 0c2080dd7514f24bb546edba2d7ac40c4b0f4ec0
tech-stack:
  added: []
  patterns: [field-by-field public observation checks, clean-reference retry comparisons, proof-bound read-only checkout fingerprints]
key-files:
  created:
    - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/LIBFUTURO-FIT.md
    - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/deferred-items.md
  modified:
    - examples/installed-consumer/consumer.c
    - examples/installed-consumer/README.md
    - scripts/check-installed-consumer.sh
    - scripts/check-installed-consumer.cmake
    - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-VALIDATION.md
key-decisions:
  - Keep the Gamebloke v1 API as the only demonstrated GBA consumer route; the inspected LibFuturo registry has no GBA/AGB profile and the shared contract does not express the measured timed-input schedule or strict cycle ceiling.
  - Keep hardware qualification unknown and defer any LibFuturo adoption or contract change until a GBA-specific profile passes a second isolated consumer proof.
requirements-completed: [EVID-02, INT-01]
coverage:
  - id: D1
    description: Installed consumer proves five refusal statuses, unchanged observations and caller storage, and clean-equivalent valid retries.
    requirement: EVID-02
    verification:
      - kind: integration
        ref: "sh scripts/check-installed-consumer.sh --negative-controls --check-fit"
        status: pass
    human_judgment: false
  - id: D2
    description: Four-dimension LibFuturo fit assessment cites actual consumer evidence, current source identity, contract and profile documents, and concrete follow-up evidence.
    requirement: INT-01
    verification:
      - kind: other
        ref: ".planning/phases/21-installed-consumer-proof-and-libfuturo-fit/LIBFUTURO-FIT.md"
        status: pass
    human_judgment: true
    rationale: The evidence is automated, but a future dependency or contract adoption remains an owner decision.
duration: "at least 51 min; setup before the first task commit was not measured"
completed: "2026-11-24"
status: complete
---

# Phase 21 Plan 02: Installed Consumer Refusals and LibFuturo Fit Summary

**The installed consumer now proves atomic refusals and retries, and the LibFuturo assessment is tied to fresh local proof and read-only source identities.**

## Performance

- **Duration:** At least 51 minutes from the beginning of the recorded execution window; setup before the first task commit was not measured.
- **Started:** Before the Task 1 commit at `2026-11-23T23:12:06-05:00`; exact plan start was not captured.
- **Completed:** `2026-11-24T00:01:32-05:00` at the Task 2 commit; summary and state bookkeeping followed.
- **Tasks:** 2
- **Files modified or created:** 7 unique task files.
- **Measured diff:** 88,604 changed characters, or 22,151 estimated tokens (`chars / 4`).

## Accomplishments

- Added installed-consumer checks for `content_refused`, `invalid_argument`, `insufficient_capacity`, `work_exhausted`, and `insufficient_capacity` across short ROM, undersized advance options, short audio, bounded-work exhaustion, and short video requests. Each case preserves field-by-field public observations and relevant caller bytes, then compares the corrected retry with a clean reference.
- Proved a positive bounded probe: 128 requested units completed at cycle 1,214 within a 2,048-cycle budget and emitted two audio frames. A separate input event at cycle 1,536 changes guest case 21001 to `FAIL`, with final logical mask 2.
- Added `--check-fit`. The local checker binds the report to the normalized proof, fixture and diagnostic-source identity, installed consumer and public header hashes, toolchain, and current read-only LibFuturo HEAD, relevant dirty status, and reviewed file hashes. It rejects stale digest and missing-dimension controls.
- Documented input timing, bounded work, output ownership, and evidence semantics with measured Gamebloke observations and exact LibFuturo contract/profile references. The inspected checkout at `../libfuturo` was HEAD `4177a43e67312e2db88ab21cba13aa7350063105`; its relevant dirty paths and content hashes are listed in the report. The broader checkout contained unrelated owner work, which was left untouched.
- Preserved the diagnostic only under ignored `build/phase21-local/`. Its SHA-256 remained `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`; no public CI, upload, redistribution, LibFuturo build, or external source change occurred.

## Verification

| Check | Result |
|---|---|
| `sh scripts/check-installed-consumer.sh --negative-controls --check-fit` | Passed; evidence at `build/phase21-local/evidence/20261124T045448Z-27148/`; local elapsed time 15 seconds. Normalized proof SHA-256: `645f8466cd04189c174fe6df47046882fe74e65b8fceb62c4850d30882430651`. |
| Stale proof digest and missing fit dimension controls | Both rejected for their expected reasons. LibFuturo revision, relevant status, and fingerprints rechecked read-only. |
| `cmake --workflow --preset ci` | Not green. The configure step reported 2.0 seconds; Ninja's build log spans 6.002 seconds; the CTest step took 1,301.43 seconds. Total workflow wall time was 1,309.47 seconds. |
| CTest `ci` selection | 105 of 1,277 cases ran before `stopOnFailure`: 104 passed and `hygiene.tree` failed. The remaining 1,172 cases did not start. |
| Targeted `hygiene.tree` retest after removing this report's absolute checkout paths | Still fails only on older absolute home-path references in Phase 20 summary/verification artifacts and Phase 21 research; it no longer flags `LIBFUTURO-FIT.md`. See `deferred-items.md`. |
| Workflow `ci-post` | Not reached. The post inventory contains `inventory.junit`; it was not run. The canonical workflow must be rerun after the prior planning-artifact hygiene findings are handled. |

## Task Commits

1. **Task 1: Prove public refusal atomicity and valid retries** — `b81d318` (`test(21-02): prove installed consumer refusals and retries`)
2. **Task 2: Evaluate LibFuturo using measured results** — `0c2080d` (`feat(21-02): bind local consumer proof to LibFuturo fit`)

The final plan metadata commit is recorded separately after the summary and GSD state updates.

## Security and ASVS L1 Mitigation Review

- **T-21-03:** The installed consumer checks exact refusal statuses, full public pre/post observations, canaries, zero committed cycles, and clean-equivalent retries using live disjoint objects.
- **T-21-06:** The report checker binds the four required sections to the current proof and source evidence; stale digest and omitted-dimension negative controls fail.
- **T-21-07:** LibFuturo inspection uses `GIT_OPTIONAL_LOCKS=0`, hashes only named relevant files, and performs no build, checkout, edit, fetch, or publication.
- **T-21-SC:** No packages or external source were fetched; the diagnostic and raw observations remain local and ignored.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Kept fit-reference rows dimension-specific**
- **Found during:** Task 2
- **Issue:** CMake treated semicolons inside reference rows as list separators, causing a row to be checked against another dimension's evidence markers.
- **Fix:** Encoded per-dimension references with an explicit delimiter and added an all-headings preflight so an omitted row fails with its own diagnostic.
- **Files modified:** `scripts/check-installed-consumer.cmake`
- **Verification:** The focused gate passed and the missing-dimension control failed for the expected heading.
- **Committed in:** `0c2080d`

**2. [Rule 1 - Bug] Removed absolute local checkout paths from the report**
- **Found during:** Canonical workflow verification
- **Issue:** The hygiene gate flagged the two absolute local paths added to the report.
- **Fix:** Replaced them with the relative adjacent-checkout locator `../libfuturo`; the checker still validates current HEAD, status, and file fingerprints.
- **Files modified:** `.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/LIBFUTURO-FIT.md`
- **Verification:** Focused fit gate passed; targeted hygiene retest no longer flags this report.
- **Committed in:** `0c2080d`

**Total deviations:** 2 auto-fixed issues. The remaining hygiene findings are pre-existing files outside this plan's declared scope and are recorded in `deferred-items.md` for the phase owner.

## Issues Encountered

The full canonical workflow is not green because `hygiene.tree` finds absolute home-path references in the existing Phase 20 summary/verification artifacts and Phase 21 research. Plan 21-02 leaves those files unchanged. The phase owner will resolve them before phase verification and rerun the canonical workflow; no claim is made that the current full suite passed.

## User Setup Required

None.

## Next Phase Readiness

Both Plan 21-02 deliverables are committed and their focused gates pass. The phase is ready for verification only after the prior planning-artifact hygiene findings are resolved and the full canonical workflow reaches its `ci-post` step. The fit report is a measured assessment, not approval to adopt LibFuturo.

---
*Phase: 21 — Installed Consumer Proof and LibFuturo Fit*
*Completed: 2026-11-24*

## Self-Check: PASSED

All task output files and both atomic task commits were found; the commit hashes are ancestors of the current plan branch.
