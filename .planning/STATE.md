---
gsd_state_version: "1.0"
milestone: v15.0
milestone_name: First Visible Session
current_phase: 50
current_phase_name: Contract, Registry, Profile, and HLE Boot State
status: verifying
stopped_at: Completed 50-06-PLAN.md
last_updated: "2026-12-10T07:09:10.561Z"
last_activity: 2026-12-10
last_activity_desc: Phase 50 execution started
state_head: 6d2b29bfea5d6eae909869bbf94d85fa47317c03
progress:
  total_phases: 6
  completed_phases: 0
  total_plans: 6
  completed_plans: 6
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-09)

**Core value:** A fresh Gamebloke instance, given a named GBA profile, content, and
timed logical input, produces deterministic, observable, evidence-backed machine
behavior — and every result says exactly what it proves and what it does not.
**Current focus:** Phase 50 — Contract, Registry, Profile, and HLE Boot State

## Current Position

Phase: 50 (Contract, Registry, Profile, and HLE Boot State) — EXECUTING
Plan: 6 of 6
Status: Phase complete — ready for verification
Last activity: 2026-12-10 — Phase 50 execution started

Progress: [░░░░░░░░░░] 0% (0/6 phases, 0 plans)


## Performance Metrics

**Velocity:** v14.0 complete (5/5 phases, 15/15 plans, 100%).
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 45 P01 | 2min | 3 tasks | 6 files |
| Phase 45 P02 | 3min | 2 tasks | 7 files |
| Phase 45 P03 | 10min | 3 tasks | 11 files |
| Phase 45 P04 | 22min | 3 tasks | 9 files |
| Phase 46 P01 | 12 | 2 tasks | 12 files |
| Phase 46 P02 | 29 | 3 tasks | 7 files |
| Phase 46 P03 | 10min | 2 tasks | 3 files |
| Phase 46 P04 | 5min | 3 tasks | 9 files |
| Phase 47 P01 | 15m | 2 tasks | 9 files |
| Phase 47 P02 | ~10m | 2 tasks | 3 files |
| Phase 48 P01 | 3 | 2 tasks | 5 files |
| Phase 49 P01 | 4m | 3 tasks | 8 files |
| Phase 49 P02 | 11m25s | 2 tasks | 4 files |
| Phase 49 P03 | 2m46s | 1 tasks | 2 files |
| Phase 50 P01 | 14min | 1 tasks | 11 files |
| Phase 50 P02 | 9min | 2 tasks | 9 files |
| Phase 50 P03 | 6min | 3 tasks | 5 files |
| Phase 50 P04 | 7min | 2 tasks | 8 files |
| Phase 50 P05 | 6 min | 1 tasks | 5 files |
| Phase 50 P06 | 8min | 3 tasks | 7 files |

## Blockers/Concerns

- **G4 owner gate — RESOLVED 2026-12-08:** the owner authorized S1 (original,
  specification-based HLE for `cpuset` and the `agb-hle` profile). The gate was
  `blocking-human`; the decision record is committed before implementation.
- **SWI 0x0B identity** is secondary-source-qualified (GBATEK + GBA BIOS
  Reference); the primary AGB System Call Reference remains unlocated. Label the
  identity as such, not primary-source-confirmed.
- **Rights:** no Nintendo BIOS bytes, no BIOS file, no save access, and no
  private content in public CI. The Golden Sun replay stays local/private.
- **Real-time target — OPEN owner gate (deferred for v15.0):** the owner chose
  characterization-only for v15.0, so no target or regression bar applies this
  milestone. The measured rate is ~7 FPS against 59.7 Hz (0.10-0.13x) on the
  patched Arkanoid fixture; a target remains a decision for a later milestone.
- **libfuturo extension requests — OPEN owner gate:** draft the 16-bit video and
  intra-advance input requests; filing them is external publication.

## Accumulated Context

### Decisions

- v15.0 roadmap: six phases (50-55) mapping HLE-11 through HLE-30 with 100%
  coverage; Phase 53 depends only on Phase 50 and may run parallel with Phase
  52; performance stays characterization-only; presentation/playability and the
  Golden Sun replay keep their existing `blocking-human`/local gates. See
  `ROADMAP.md` and `.planning/research/v15.0-first-visible-session/SUMMARY.md`.
- v14.0 scope: opt-in `agb-hle` profile, closed specification-based HLE registry
  (`cpuset` first), semantic and refusal tests in public CI, one owner-authorized
  local Golden Sun replay advancing past SWI 0x0B. See
  `.planning/research/V14.0-MILESTONE-SCOPE.md`.
- [Phase 45]: Phase 45 records use phase-specific schemas and an ordered-key hermetic gate (gates.phase45.records.unit); the G4 record is committed before the identity record and the gate.
- [Phase 45]: Version minimums read contract_version with a profile_version fallback through one helper, so agb v16 behavior and its negative controls stay unchanged
- [Phase 45]: profile.lint.agb-hle is registered in the ci and hygiene lanes only; asan.txt is intentionally unchanged
- [Phase 45]: Resolve the HLE registry once at script entry and pass its names to gbl__profile_required_fields via GBL_HLE_NAMES, so the closure helper does no file I/O
- [Phase 45]: Compare provider names and hle.services as case-sensitive sets (dedupe and sort) so order and provider duplicates do not affect equality
- [Phase 45]: Accept a negated Nintendo-equivalence claim in either word order while rejecting an unnegated one, matching claim polarity rather than the bare word
- [Phase 45]: Keep -DHLE= optional so the older 4-arg profile selection tests and the default agb profile are unaffected
- [Phase 45]: Treat the --profile file as hostile: one bounded read, depth-aware key scan, and refusal of duplicate/nested keys, escapes, NUL, non-UTF-8, and trailing garbage
- [Phase 45]: Map profile read failures to distinct refusal codes: profile-missing, profile-unreadable, bad-bios-provider, all REFUSED + guest-not-executed
- [Phase 45]: Keep claim.machine/boot/cart and the nested audio/phase10 observations fixed; only claim.bios_provider is profile-driven
- [Phase 46]: HLE dispatch happens at decode: mask 0 keeps the SWI exception path; a registered service schedules a sequential HLE unit; an unregistered service stops unsupported-hle-swi
- [Phase 46]: ARM service number is bits 23:16 (EF0B0000); Thumb service is the low byte (DF0B)
- [Phase 46]: Count 0 is a continuing Z-setting no-op (dispatch-only charge); the source guard stops terminally at the SWI PC with Z and no writes; r3=0x170 only on success and 32-bit transfers advance r0/r1 while 16-bit leave them unchanged
- [Phase 46]: Runner maps only an exact byte-wise hle:cpuset provider token to GBL_HLE_SERVICE_CPUSET; every other token returns 0
- [Phase 46]: The profile-derived HLE mask is installed after ROM identity verification and before the run loop; a setter refusal is a stable hle-service-mask-refused harness failure
- [Phase 46]: Dispatch-observable runner cases assert GUEST_STOP status and reason tokens, not the isolated CPU unit's zero cycle/instruction accounting
- [Phase 46]: The parity gate compares per-name SWI mappings against contracts/hle-services.json and pins cpuset to SWI 11 and mask bit 0 read from include/gamebloke/gamebloke.h
- [Phase 46]: The determinism mutation control asserts only the destination digest changes while trace/cycles/instructions/mailbox stay identical, proving sensitivity to copied destination bytes
- [Phase 47]: Mailbox-first layout in owned-hle-cpuset.gba: entry branch jumps to the CpuSet block at 0x138, which branches back to the 0xC0 mailbox only on verified success
- [Phase 47]: A destination mismatch holds a bounded loop rather than writing a second FAIL mailbox, preserving ARM-only 0x240-byte layout
- [Phase 47]: Install agb-hle.json in the default component; both exact-layout gates and the relocated runner consume share/gamebloke/profiles/agb-hle.json.
- [Phase 48]: Next stop is no-bios-irq at PC 0x08006866 after 198,573 cycles; it is outside the implemented cpuset HLE subset, so the record stops there without inference.
- [Phase 48]: The tracked 48-REPLAY.md omits the ROM SHA-256 and input digest; they stay only in ignored private evidence.
- [Phase 48]: gates.phase48.replay.unit is ci-lane only and hermetic; it refuses 64-hex digests, private/home paths, BIOS/save filenames, binary content, non-advancing cycles and a prior-stop PC.
- [Phase 49]: Overclaim regexes match assertive verb forms only; bare nouns, negated non-claims and unrelated uses pass.
- [Phase 49]: The phase49 evidence gate is registered in the shared ci+hygiene block with the records label.
- [Phase 49]: Diagnostics is recorded as a true pass, not a skip, because the pinned ARM toolchain receipt was present.
- [Phase 49]: Fixed the pre-existing diagnostics.native.hle inventory gap that blocked the required diagnostics configure (Rule 3 blocking fix).
- [Phase 49]: Cleared stale local determinism-matrix scratch state generated by an older generator; no source, test, or profile behavior changed.
- [Phase 49]: Auto-merge was attempted and refused by the repository (enablePullRequestAutoMerge disabled); the timeout PR was left open rather than force-merged or ruleset-bypassed.
- [Phase 49]: The phase44 trace timeout change is committed on ci/phase44-trace-timeout off origin/main, not on the phase branch; the phase branch retains TIMEOUT 60.
- [Phase 50]: Registry schema is gamebloke.hle-services/2 with an explicit kind per service; cpufastset is the tracer entry
- [Phase 50]: GBL_HLE_SERVICE_TABLE is five fields (name, kind, swi, mask_bit, planner); planner none takes a named stop, never the CpuSet planner
- [Phase 50]: GBL_HLE_NO_SWI is UINT32_MAX and skips irq rows in the SWI lookup
- [Phase 50]: The closed set is six services; irq is kind irq with no SWI and no encodings, and GBL_HLE_NO_SWI keeps it out of the SWI lookup.
- [Phase 50]: Mask bits 2-5 are halt, intrwait, vblankintrwait, and irq; GBL_HLE_SERVICE_MASK_ALL is six bits.
- [Phase 50]: The parity gate pins the full mask-bit order and adds irq-with-SWI and irq kind-drift controls.
- [Phase 50]: Runner provider parser validates token shape and count first, then resolves names, so an over-six-token list is TOO_MANY even when a name is unknown
- [Phase 50]: TOO_MANY shares unknown-hle-service with UNKNOWN; MALFORMED uses malformed-hle-provider; duplicates are idempotent
- [Phase 50]: The mask-0 differential compares no-profile and bios_provider none status, reason, cycles, instructions, and trace bytes exactly
- [Phase 50]: profile_version becomes 2 while contract_version stays 16, preserving the cloned v16 policy minimum-version checks
- [Phase 50]: bios_boot_state carries project-selected, UNKNOWN, and not-nintendo-bios-equivalent labels so the profile cannot imply BIOS equivalence
- [Phase 50]: the provider and hle.services arrays name the same six services in the same order, at the runner's six-token bound
- [Phase 50]: The boot-state value check runs from gbl__profile_required_fields and is gated on a non-empty hle.services array, so agb v16 skips it and the required-fields-only negatives still reach it.
- [Phase 50]: The equivalence label gets its own reason code so an unnegated Nintendo BIOS claim is reported as bad-bios-boot-state-equivalence, not a generic value mismatch.
- [Phase 50]: The doc sync compares the whole pinned ## BIOS boot state table exactly, so a stale value, a missing section, or an extra row all report doc-bios-boot-state-mismatch.
- [Phase 50]: The boot state is applied by an explicit gbl_machine_apply_hle_boot_state, never as a side effect of gbl_machine_set_hle_services, so low-level CPU tests that set only the mask keep their state.
- [Phase 50]: The apply refuses a null, uninitialized, clocked, or retired machine without mutation, pinning the reset/ROM-load window.
- [Phase 50]: The runner calls the apply only when the installed mask is nonzero, so the mask-0 no-BIOS path is untouched.
- [Phase 50]: gates.hle.parity.unit parses the five C boot-state constants and the profile bios_boot_state object, requiring equal values and zero flag-word and handler-pointer values.

### Pending Todos

None yet.

## Session Continuity

Last session: 2026-12-10T07:09:10.543Z
Stopped at: Completed 50-06-PLAN.md
Resume file: None

## Operator Next Steps

- Owner: confirm a real-time target and regression bar (open gate; not required
  for v15.0, which stays characterization-only).
- Next: `/gsd-plan-phase 50` (Contract, Registry, Profile, and HLE Boot State).
- Later owner gates: presentation/playability/real-time (Phase 54), libfuturo
  extension-request filing (Phase 55), license/publication.
