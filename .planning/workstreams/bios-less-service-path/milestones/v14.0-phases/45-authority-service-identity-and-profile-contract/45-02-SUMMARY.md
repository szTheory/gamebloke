---
phase: 45-authority-service-identity-and-profile-contract
plan: 02
subsystem: profile-contract
tags: [hle-registry, profile-version, contract-version, cmake-validator, doc-sync, ctest, inventory]

# Dependency graph
requires:
  - phase: 45-authority-service-identity-and-profile-contract
    plan: 01
    provides: G4 S1 authorization and the secondary-source-qualified SWI 0x0B identity record
provides:
  - closed HLE service registry authority (contracts/hle-services.json, schema gamebloke.hle-services/1)
  - opt-in agb-hle profile (profile_version 1, contract_version 16, bios_provider hle:cpuset)
  - synchronized docs/profile-agb-hle.md narrative
  - contract_version-with-fallback at the four policy-version minimums
  - profile.lint.agb-hle CI gate in the ci and hygiene lanes
affects: [45-03-registry, 45-04-runner, phase-46-hle-dispatch, phase-47-installed-consumer]

actuals:
  tokens: 96492
  tasks: 2
  commits: 2

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Clone the existing profile/narrative byte-for-byte, then patch only the locked delta; let the validator prove table equality"
    - "A lineage keeps profile_version as its own revision while contract_version names the shared policy contract the cloned sections implement"

key-files:
  created:
    - contracts/hle-services.json
    - profiles/agb-hle.json
    - docs/profile-agb-hle.md
  modified:
    - cmake/CheckProfile.cmake
    - tests/gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt

key-decisions:
  - "Add a gbl__profile_policy_version helper that prefers a valid contract_version and falls back to profile_version, rather than editing four sites inline"
  - "Keep the finding codes and message text unchanged so profile.nc.bad_version and profile.nc.cpu_policy_value still exercise the fallback"
  - "Register profile.lint.agb-hle in the ci and hygiene lanes only; asan.txt is intentionally unchanged"

patterns-established:
  - "Version-minimum fallback: a profile may separate its lineage revision from the shared contract revision without weakening the default profile"
  - "Full-clone narrative: copy the whole synchronized doc and patch only title/authority/version/provider/sole-profile prose"

requirements-completed: [HLE-02]

coverage:
  - id: D1
    description: "Closed HLE registry authority exists (schema gamebloke.hle-services/1) with cpuset as the only service and its SWI/encodings/identity/parameters/guard/return/evidence ceiling"
    requirement: "HLE-02"
    verification:
      - kind: unit
        ref: "cmake -DPROFILE=profiles/agb-hle.json -DDOC=docs/profile-agb-hle.md -DREGISTRY=registry/disputes.json -DVOCAB=contracts/evidence.json -P cmake/CheckProfile.cmake"
        status: pass
    human_judgment: false
  - id: D2
    description: "Opt-in agb-hle profile declares profile_version 1, contract_version 16, bios_provider hle:cpuset, and hle.services [cpuset]; profiles/agb.json stays byte-identical"
    requirement: "HLE-02"
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^profile\\.lint\\.agb-hle$'"
        status: pass
      - kind: integration
        ref: "git diff --exit-code -- profiles/agb.json"
        status: pass
    human_judgment: false
  - id: D3
    description: "The four policy-version minimums read contract_version with a fallback to profile_version; agb v16 lint and its negative controls still pass"
    requirement: "HLE-02"
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^(profile|contract)\\.' (48/48 passed, incl. profile.nc.bad_version, profile.nc.cpu_policy_value)"
        status: pass
    human_judgment: false

# Metrics
duration: 3min
completed: 2026-12-09
status: complete
plan_head_before: 8abb01e725c0d6665962b7199fddf592374af34b
plan_head_after: 8261bb749cf5ce8caf694022ea19a1db0a18a650
---

# Phase 45 Plan 02: Closed HLE Registry and agb-hle Profile Summary

**A closed `cpuset` HLE registry, an opt-in `agb-hle` profile (lineage v1 / contract v16), its full synchronized narrative, and a `contract_version` fallback that keeps `agb` v16 green.**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-09T04:34:12Z
- **Completed:** 2026-12-09T04:37:38Z
- **Tasks:** 2
- **Files modified:** 7 (3 created, 4 modified)

## Accomplishments

- `contracts/hle-services.json` establishes the closed registry authority (`schema: gamebloke.hle-services/1`) with exactly one service, `cpuset`: SWI 11, Thumb `DF0B`, ARM `EF0B0000`, `secondary-source-qualified` identity, the two secondary sources, parameter roles, the `0x00000000-0x01FFFFFF` guard with Z-on-abort, no defined return, and the no-Nintendo-equivalence evidence ceiling.
- `profiles/agb-hle.json` clones `profiles/agb.json` with only the locked delta: `profile_version: 1`, `contract_version: 16`, `bios_provider: "hle:cpuset"`, and `hle.services: ["cpuset"]`. `profiles/agb.json` is byte-identical (`git diff --exit-code` empty).
- `docs/profile-agb-hle.md` is the full 1,231-line synchronized narrative: title, authority path, the `profile_version: 1` line, the version paragraph, the Machine prose, the BIOS-provider prose (now the closed registry), the sole-profile prose, and the Unmodeled intro were patched; every synchronized heading and table is otherwise identical.
- `cmake/CheckProfile.cmake` gains `gbl__profile_policy_version`, used at the CPU (≥5), IRQ (≥7), PPU (≥15), and audio (≥16) minimums. It prefers a valid `contract_version` and falls back to `profile_version`; finding codes and message text are unchanged.
- `profile.lint.agb-hle` is registered beside `profile.lint` and listed in `tests/inventory/ci.txt` and `tests/inventory/hygiene.txt`; `asan.txt` is intentionally untouched because `gates.cmake` is not included in that lane.

## Task Commits

Each task was committed atomically:

1. **Task 1: Create the registry, profile, and narrative authorities; add the contract_version fallback** - `32f9ef0` (feat)
2. **Task 2: Register `profile.lint.agb-hle` and update the test inventory** - `8261bb7` (test)

**Plan metadata:** final `docs(phase-45)` commit (summary, state, roadmap, requirements)

## Files Created/Modified

- `contracts/hle-services.json` - closed HLE service registry authority; `cpuset` is the only entry
- `profiles/agb-hle.json` - opt-in profile: lineage v1, contract v16, `hle:cpuset`, `hle.services [cpuset]`
- `docs/profile-agb-hle.md` - full synchronized narrative cloned from `docs/profile-agb.md`
- `cmake/CheckProfile.cmake` - `gbl__profile_policy_version` helper and four fallback sites
- `tests/gates.cmake` - `profile.lint.agb-hle` gate registered after `profile.lint`
- `tests/inventory/ci.txt` - `profile.lint.agb-hle gate,profile`
- `tests/inventory/hygiene.txt` - `profile.lint.agb-hle gate,profile`

## Decisions Made

- Implemented the version preference as one `gbl__profile_policy_version` helper instead of four inline copies, so the fallback rule lives in one place.
- Kept the four finding codes and exact message strings (`profile_version: expected N or later ...`) unchanged, preserving the existing `profile.nc.bad_version` and `profile.nc.cpu_policy_value` controls.
- Kept the success line untouched, so `profile.lint.agb-hle` reports `ok (agb v1, 11 timing constants, 13 unmodeled)` and `profile.lint` still reports `ok (agb v16, ...)`.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- A pre-existing uncommitted change to `.planning/config.json` (mode/routing settings) was present before execution and was left untouched by this plan.
- The tracer feedback gate re-ran the automated `<verify>` end-to-end (auto-advance active) and passed before Task 2 began.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The profile-contract authority layer is in place for Phase 46 dispatch and Phase 47's installed-consumer work.
- `profile.lint` (agb v16) and `profile.lint.agb-hle` both pass; the 48-test `^(profile|contract)\.` selector is green, so the `contract_version` fallback did not weaken the default contract.
- The registry is closed at `cpuset`; any added service is a deliberate contract change for a later phase.
- No BIOS bytes, BIOS file, or private content were added; the registry is specification text only.

## Self-Check: PASSED

- `contracts/hle-services.json`, `profiles/agb-hle.json`, and `docs/profile-agb-hle.md` exist.
- `git diff --exit-code -- profiles/agb.json` is empty (byte-identical).
- `profile.lint` and `profile.lint.agb-hle` pass (ctest 2/2); the full `^(profile|contract)\.` selector passes 48/48.
- Commits `32f9ef0` and `8261bb7` are ancestors of HEAD.

---
*Phase: 45-authority-service-identity-and-profile-contract*
*Completed: 2026-12-09*
