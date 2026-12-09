---
phase: 45-authority-service-identity-and-profile-contract
fixed_at: 2026-12-09T06:11:10Z
review_path: /Users/jon/projects/gamebloke/.planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-REVIEW.md
iteration: 1
findings_in_scope: 7
fixed: 7
skipped: 0
status: all_fixed
---

# Phase 45: Code Review Fix Report

**Fixed at:** 2026-12-09T06:11:10Z
**Source review:** `/Users/jon/projects/gamebloke/.planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 7 (CR-01, WR-01 through WR-06)
- Fixed: 7
- Skipped: 0

All fixes were applied in the main checkout; `workflow.use_worktrees` is
`false`, so no isolated worktree was created. Verification commands ran in this
same checkout and are reproducible here.

## Fixed Issues

### CR-01: The Phase 45 record gate never runs on `.planning/`-only pull requests

**Files modified:** `tests/ci_gates.cmake`, `CMakePresets.json`, `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt`, `tests/gates/phase45_routing.cmake` (new)
**Commit:** 7f3b5d1
**Applied fix:** Registered `gates.phase45.records.unit` in the ci and hygiene
lanes (outside the ci-only guard), resolving `Python3` for both lanes, and gave
the test the `records` label. Added `records` to the hygiene test-preset label
filter and listed the test in `tests/inventory/hygiene.txt`. Added a
hygiene-safe routing control (`gates.phase45.records.routing`) that fails if the
gate leaves the hygiene inventory or no hygiene filter label selects it. The
gate now runs on a `.planning/`-only pull request, which skips the heavy jobs
and runs only the always-on hygiene job.

### WR-01: HLE evidence-ceiling polarity check is both bypassable and over-strict

**Files modified:** `cmake/CheckHleServices.cmake`, `tests/gates/hle_case.cmake`
**Commit:** d9466d6
**Applied fix:** Replaced the substring checks with claim-polarity matching.
Primary-source occurrences are counted against occurrences whose negation
directly precedes the phrase, so `no primary-source claim` passes and an
unnegated occurrence fails. Nintendo BIOS equivalence is checked per
`;`/`.`-separated clause, so a negation must attach to the equivalence phrase in
the same clause; the crafted `Nintendo BIOS equivalence; not equivalent to a
project stub` is now refused. Added the crafted-equivalence negative control and
a safe negated-primary-source positive control.

### WR-02: The runner provider grammar is not the claimed exact mirror of the CMake oracle

**Files modified:** `cmake/CheckContract.cmake`, `runner/run.c`, `runner/run.h`, `docs/evidence-contract.md`, `tests/gates/profile_case.cmake`, `tests/gates/runner_case.cmake`
**Commit:** 215c546
**Applied fix:** Bounded the shared grammar to 255 bytes, the stored-provider
capacity of the runner's 256-byte claim buffer, so `profile.lint` and the
runner accept the same language. The grammar remains registry-unaware; this is
a length bound, not profile-time closure. Added controls proving a 256-byte
provider is refused and the exact 255-byte boundary is accepted, plus a runner
CLI positive that round-trips the boundary value through the claim.

### WR-03: `bad-hle-service` skips `hle.services` shape validation for non-`hle:` providers

**Files modified:** `cmake/CheckProfile.cmake`, `tests/gates/profile_case.cmake`
**Commit:** 7c07e37
**Applied fix:** `gbl__profile_hle_closure` now validates the `hle` object shape
for every provider form before the provider-type early return: a non-object
`hle`, a missing or non-array `services`, and an empty array all report
`bad-hle-service`. Added `none` + string-`hle.services` and `none` + empty
`hle.services` controls.

### WR-04: The `agb-hle` narrative claims current HLE execution that does not exist

**Files modified:** `docs/profile-agb-hle.md`
**Commit:** 89798c4
**Applied fix:** Reworded the BIOS-provider section to say the profile declares
`hle:cpuset` and states explicitly that HLE dispatch and `cpuset` execution are
not implemented until Phase 46.

### WR-05: The new `contract_version` and HLE prose are not synchronized with the authority

**Files modified:** `cmake/CheckProfile.cmake`, `docs/profile-agb-hle.md`, `tests/gates/profile_case.cmake`
**Commit:** 6a135b1
**Applied fix:** Extracted a shared standalone-version-line scanner, then added
a `contract_version` doc-sync check and a pinned-sentence check that the
narrative names the profile's `hle.services` set (new `doc-hle-mismatch`
reason). Added a standalone `contract_version: 16` line to the narrative and
controls that mutate the contract version and the service name and require the
matching findings.

### WR-06: The identity record gate does not pin `swi_thumb`, `swi_arm`, or `status` values

**Files modified:** `tests/gates/phase45_records.py`, `tests/gates/test_phase45_records.py`
**Commit:** 06097d6
**Applied fix:** Added the three expected frontmatter pairs
(`swi_thumb: 0x0B`, `swi_arm: 0x0B0000`, `status: recorded`) and a unit test
per value that mutates the real record copy and requires a finding.

## Not in scope

`fix_scope` is `critical_warning`. These findings remain in REVIEW.md:

- **WR-07** (necessity): removing the internal `provider_out`/capacity guard is
  a code-removal scope decision, not applied here.
- **IN-01**, **IN-02**, **IN-03** (info): out of scope for this run.

## Verification

- `cmake --preset hygiene` configured cleanly (the configure-time inventory
  compare accepts the new hygiene rows).
- `ctest --test-dir build/hygiene -R gates.phase45` passed both
  `gates.phase45.records.unit` and `gates.phase45.records.routing`.
- `cmake --preset ci` configured cleanly (the ci inventory accepts the updated
  labels).
- `hle.lint`, `hle.pos.copy`, `hle.nc.bad_evidence_ceiling`,
  `profile.lint`, `profile.lint.agb-hle`, `profile.pos.agb_hle`,
  `profile.nc.bad_bios_provider`, `profile.nc.bad_hle_service`,
  `profile.nc.doc_version_mismatch`, `contract.lint`, and
  `result.pos.bios_provider_forms` passed their direct script invocations.
- `tests/gates/runner_case.cmake` profile CLI positives passed, including the
  255-byte boundary provider.
- `python3 -B -m unittest test_phase45_records` passed 19 tests.

---

_Fixed: 2026-12-09T06:11:10Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
