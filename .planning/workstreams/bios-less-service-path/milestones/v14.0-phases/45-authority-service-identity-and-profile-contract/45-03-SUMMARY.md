---
phase: 45-authority-service-identity-and-profile-contract
plan: 03
subsystem: profile-contract
tags: [hle-registry, profile-closure, cmake-validator, ctest, inventory, doc-sync]

# Dependency graph
requires:
  - phase: 45-authority-service-identity-and-profile-contract
    plan: 02
    provides: closed contracts/hle-services.json registry and the opt-in agb-hle profile
provides:
  - HLE registry validator (cmake/CheckHleServices.cmake; finding family hle:)
  - bad-hle-service profile closure with optional -DHLE= registry input
  - hle_case.cmake registry controls and profile_case.cmake closure controls
  - scoped HLE name prose in the contract comment and the profile/evidence/verify docs
affects: [45-04-runner, phase-46-hle-dispatch, phase-47-installed-consumer]

actuals:
  tokens: 8586
  tasks: 3
  commits: 3

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "A closed-set validator mirrors CheckRegistry.cmake: pinned ids, one finding per reason code, and a copy positive plus one mutation per negative"
    - "A profile-time closure runs only for a grammar-valid provider and takes the registry as an optional -DHLE= input, so the grammar oracle stays registry-unaware"
    - "Order- and duplicate-insensitive set equality is done by deduplicating and sorting both sides before comparing"

key-files:
  created:
    - cmake/CheckHleServices.cmake
    - tests/gates/hle_case.cmake
  modified:
    - cmake/CheckProfile.cmake
    - cmake/CheckContract.cmake
    - tests/gates/profile_case.cmake
    - tests/gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt
    - docs/evidence-contract.md
    - docs/profile-agb.md
    - docs/verify.md

key-decisions:
  - "Resolve the registry once in script mode and expose the names to gbl__profile_required_fields through GBL_HLE_NAMES/GBL_HLE_REGISTRY_PROVIDED, so the closure helper has no file I/O of its own"
  - "Compare provider names and hle.services as case-sensitive sets (dedupe + sort), so order and grammar-allowed provider duplicates do not affect equality"
  - "Accept a negated Nintendo-equivalence claim in either word order while rejecting an unnegated one, matching claim polarity rather than the bare word"
  - "Keep the closure optional (-DHLE=) so the older 4-arg profile selection tests still pass and agb remains untouched"

patterns-established:
  - "Registry closure at profile time: a grammar-valid provider is closed against a pinned authority, while grammar failures keep their own finding"
  - "One optional input file per validator, resolved at script entry, keeps the focused required-fields controls reusable"

requirements-completed: [HLE-02]

coverage:
  - id: D1
    description: "A dedicated HLE registry validator enforces the schema and refuses a missing/unknown/duplicate/empty/empty-encoding cpuset entry with the hle: finding family"
    requirement: "HLE-02"
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^hle\\.' (hle.lint, hle.pos.copy, eleven hle.nc.* all pass)"
        status: pass
    human_judgment: false
  - id: D2
    description: "CheckProfile.cmake gains bad-hle-service: a grammar-valid hle: provider is closed against contracts/hle-services.json, refusing unknown/duplicate/empty/mismatch names"
    requirement: "HLE-02"
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^(profile\\.lint\\.agb-hle|profile\\.nc\\.bad_hle_service|profile\\.pos\\.agb_hle)$'"
        status: pass
    human_judgment: false
  - id: D3
    description: "gbl_bios_provider_valid keeps its grammar and stays registry-unaware; the contract comment and the evidence/profile/verify prose now describe the profile-time closure"
    requirement: "HLE-02"
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^(profile|hle|contract)\\.' (63/63 pass, incl. profile.nc.bad_bios_provider)"
        status: pass
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^result\\.pos\\.bios_provider_forms$'"
        status: pass
    human_judgment: false

# Metrics
duration: 10min
completed: 2026-12-09
status: complete
plan_head_before: 5c5bddd9573d28818b52be665b0f082db11cba08
plan_head_after: 176ab477667f72fbd4d3b16a2627076618688876
---

# Phase 45 Plan 03: Registry Closure Summary

**A dedicated HLE registry validator plus the `bad-hle-service` profile closure, so an unknown, misspelled, duplicate, or empty service name is refused at profile time while `gbl_bios_provider_valid` stays grammar-only.**

## Performance

- **Duration:** 10 min
- **Started:** 2026-12-09T04:44:05Z
- **Completed:** 2026-12-09T04:53:39Z
- **Tasks:** 3
- **Files modified:** 11 (2 created, 9 modified)

## Accomplishments

- `cmake/CheckHleServices.cmake` validates `contracts/hle-services.json` as a closed authority: schema, the pinned `cpuset` service, SWI 11, `DF0B`/`EF0B0000` encodings, `secondary-source-qualified` identity with both canonical secondary sources, and a no-Nintendo-equivalence evidence ceiling. It exposes `gbl_hle_services_read(<prefix> <file>)` and the `hle:` finding family.
- `tests/gates/hle_case.cmake` adds a `copy` positive and one mutation per reason code; `tests/gates.cmake` registers `hle.lint`, `hle.pos.copy`, and eleven `hle.nc.*` controls.
- `cmake/CheckProfile.cmake` gains `bad-hle-service`: after the grammar check, a grammar-valid `hle:` provider is closed against the registry. Missing/not-an-array, empty, duplicate, unknown, set mismatch, and services-without-a-provider are each refused; grammar failures keep `bad-bios-provider`.
- `profile.lint.agb-hle` now passes `-DHLE=` and exercises the closure; `profile.pos.agb_hle` and `profile.nc.bad_hle_service` cover the positive and six negative variants.
- The contract comment and `docs/evidence-contract.md`, `docs/profile-agb.md`, and `docs/verify.md` now scope the HLE name prose to profile-time validation and list `bad-hle-service` plus the `hle:` family. `profiles/agb.json` was not touched.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add the registry validator and its negative/positive controls** - `2332450` (feat)
2. **Task 2: Add the `bad-hle-service` profile closure and its controls** - `a5d39ff` (feat)
3. **Task 3: Update the commentary and the now-false docs prose** - `176ab47` (docs)

**Plan metadata:** final `docs(phase-45)` commit (summary, state, roadmap, requirements)

## Files Created/Modified

- `cmake/CheckHleServices.cmake` - registry schema/membership validator; `hle:` finding family
- `tests/gates/hle_case.cmake` - registry copy positive plus one negative per reason code
- `cmake/CheckProfile.cmake` - `bad-hle-service` header entry, optional `-DHLE=` wiring, and the closure helper
- `cmake/CheckContract.cmake` - comment-only scoping; `gbl_bios_provider_valid` body unchanged
- `tests/gates/profile_case.cmake` - `agb_hle` positive and `bad_hle_service` branches; `-DHLE=` on the shared commands
- `tests/gates.cmake` - `hle.*` registrations, `profile.nc.bad_hle_service`, `profile.pos.agb_hle`, and `-DHLE=` on `profile.lint.agb-hle`
- `tests/inventory/ci.txt` - the new `hle.*` and profile rows
- `tests/inventory/hygiene.txt` - the same rows in the hygiene lane
- `docs/evidence-contract.md` - names are grammar-only in the result validator; profile validation checks the registry
- `docs/profile-agb.md` - Machine and BIOS-provider prose scoped to `agb` and the result validator
- `docs/verify.md` - `bad-hle-service` in the profile list and a new `hle:` family line

## Decisions Made

- The registry is resolved once at script entry (`gbl_hle_services_read`) and the names are handed to `gbl__profile_required_fields` via `GBL_HLE_NAMES`/`GBL_HLE_REGISTRY_PROVIDED`; the closure helper does no file I/O and stays easy to call from the focused required-fields path.
- Provider names and `hle.services` are compared as case-sensitive sets after deduplicating and sorting, so ordering and grammar-allowed provider duplicates cannot cause a false mismatch.
- The Nintendo-equivalence ceiling check matches claim polarity: a negation before either "Nintendo" or "equivalence" passes, so the real "no Nintendo BIOS equivalence" ceiling stays green.
- `-DHLE=` stays optional so the older four-argument profile selection tests and the default `agb` profile are unaffected.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- The first cut of the Nintendo-equivalence regex only matched "Nintendo ... equivalence" word order; the "equivalent to the Nintendo BIOS" control caught it, and the check now accepts a negation before either word while rejecting an unnegated claim.
- The duplicate-service control initially read `hle.services[0]` (a string) and re-set it without JSON quotes, which tripped `mutate: bad-path`; the mutation now wraps the copied name in quotes.
- A pre-existing uncommitted change to `.planning/config.json` was present before execution and was left untouched by this plan.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The registry closure boundary is complete: unknown/duplicate/empty/mismatch names are refused with `bad-hle-service`, and grammar failures still use `bad-bios-provider`.
- The full `^(profile|hle|contract)\.` selector passes 63/63, and `result.pos.bios_provider_forms` passes, proving `gbl_bios_provider_valid` was not made registry-aware.
- The closed registry remains `cpuset`-only; adding a service stays a deliberate contract change for a later phase.
- No Nintendo BIOS bytes, BIOS file, or private content were added.

## Self-Check: PASSED

- `cmake/CheckHleServices.cmake` and `tests/gates/hle_case.cmake` exist.
- `git diff --exit-code -- profiles/agb.json` is empty (byte-identical).
- `ctest -R '^hle\.'` passes 13/13; `profile.lint.agb-hle`, `profile.nc.bad_hle_service`, and `profile.pos.agb_hle` pass; the 63-test profile/hle/contract selector passes.
- Commits `2332450`, `a5d39ff`, and `176ab47` are ancestors of HEAD.

---
*Phase: 45-authority-service-identity-and-profile-contract*
*Completed: 2026-12-09*
