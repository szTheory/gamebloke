---
gsd_state_version: "1.0"
milestone: v15.0
milestone_name: First Visible Session
current_phase: 54
current_phase_name: Visible RetroArch Session and Golden Sun Replay
status: verifying
stopped_at: Phase 55 complete, ready to verify Phase 54
last_updated: "2026-12-10T22:56:05.993Z"
last_activity: 2026-12-10
last_activity_desc: Phase 55 complete, transitioned to Phase 54
state_head: 39fb351551d8cfaf014accff45719231ca9436f0
progress:
  total_phases: 6
  completed_phases: 5
  total_plans: 30
  completed_plans: 30
  percent: 83
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-09)

**Core value:** A fresh Gamebloke instance, given a named GBA profile, content, and
timed logical input, produces deterministic, observable, evidence-backed machine
behavior — and every result says exactly what it proves and what it does not.
**Current focus:** Phase 55 — Re-profile, jsmolka, libfuturo, and Close-out

## Current Position

Phase: 54 — Visible RetroArch Session and Golden Sun Replay
Plan: 6
Status: Phase complete — ready for verification
Last activity: 2026-12-10 — Phase 55 complete, transitioned to Phase 54

Progress: [████████░░] 83% (5/6 phases, 30/30 plans)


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
| Phase 51 P01 | 11min | 2 tasks | 7 files |
| Phase 51 P02 | 10 min | 2 tasks | 7 files |
| Phase 51 P03 | 8min | 2 tasks | 1 files |
| Phase 51 P04 | 10min | 2 tasks | 4 files |
| Phase 52 P01 | 5 min | 2 tasks | 6 files |
| Phase 52 P02 | 4 min | 2 tasks | 4 files |
| Phase 52 P03 | 1 min | 2 tasks | 3 files |
| Phase 52 P04 | 10 min | 2 tasks | 2 files |
| Phase 53 P01 | 5 min | 2 tasks | 7 files |
| Phase 53 P02 | 2 min | 2 tasks | 4 files |
| Phase 53 P03 | 4 min | 2 tasks | 7 files |
| Phase 53 P04 | 3 min | 1 tasks | 1 files |
| Phase 54 P01 | 3min | 2 tasks | 4 files |
| Phase 54 P05 | 9min | 2 tasks | 6 files |
| Phase 54 P02 | 3min | 3 tasks | 2 files |
| Phase 54 P03 | 17min | 3 tasks | 8 files |
| Phase 54 P04 | 6min | 2 tasks | 8 files |
| Phase 54 P06 | 2min | 2 tasks | 3 files |
| Phase 55 P01 | 7min | 2 tasks | 5 files |
| Phase 55 P02 | 6min | 2 tasks | 4 files |
| Phase 55 P03 | 2min | 2 tasks | 6 files |
| Phase 55 P04 | 2min | 2 tasks | 23 files |
| Phase 55 P05 | 8min | 2 tasks | 7 files |
| Phase 55 P06 | 21min | 2 tasks | 8 files |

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
  milestone. The Phase 55 re-profile measured 20.37-23.86 guest FPS against
  59.7275 Hz (0.3411-0.3994x) on the patched Arkanoid fixture; the pre-fix
  Phase 41 characterization was ~7 FPS (0.10-0.13x). A target remains a
  decision for a later milestone.
- **libfuturo extension requests — OPEN owner gate:** draft the 16-bit video and
  intra-advance input requests; filing them is external publication.
- **HLE-25 owner session — OPEN `blocking-human`:** the permitted-host RetroArch
  session has not run; the v15.0 milestone is not complete until it does and
  `/gsd-verify-work 54` passes.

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
- [Phase 51]: Sentinel is 0x03007FF4 in the BIOS-reserved IWRAM tail; sentinel - 4 is also accepted, and the resume PC comes from the popped LR, never the sentinel value
- [Phase 51]: The IRQ entry charges one internal cycle through unit.internal_cycles; the six frame writes and six epilogue reads are normal bus data slots so the time components reconcile
- [Phase 51]: Epilogue register effects pin GBL_CPU_MODE_IRQ literally because SUBS PC, LR, #4 restores CPSR from SPSR_irq before the sentinel gate fires
- [Phase 51]: The trampoline never acknowledges IF or writes 0x03007FF8; tests clear IF to simulate the guest handler's ack before the resume run
- [Phase 51]: IRQ handler pointer validation classifies zero/BIOS/IO/unaligned/unmapped/ROM-tail with distinct named stops before any fetch or write; bit 0 forces ARM and bit 1 is an unaligned stop.
- [Phase 51]: A re-entrant IRQ is refused with hle-irq-nested before the pointer read or stack touch, preserving SPSR_irq, LR_irq, and the frame.
- [Phase 51]: Plan 51-03 needed no src/cpu.c change: the plan-01 sentinel gate and epilogue advance already satisfy all four documented return forms, so the work is evidence-only
- [Phase 51]: The must-not flag-word no-write proof is a nonzero before/after capture at 0x03007FF8, not a trace-address assertion, because the BX LR sentinel refill reads that word and a trace record carries no direction
- [Phase 51]: The registry tag change is the only production-data change: src/cpu.c already dispatches the irq planner from the boundary sampler, so the tag names implemented behavior without touching any mask-0 path
- [Phase 51]: The parity gate maps planner tags with an explicit cpuset/irq dict plus a default none, and test_irq_planner_tag_fails fails if the irq row drifts back to none
- [Phase 51]: The contract return text and profile narrative describe the same frame, sentinel, return forms, pointer classes, and nested refusal; the evidence ceiling stays verbatim
- [Phase 51]: No new profile field records the sentinel; it stays in the phase record and GBL_HLE_IRQ_RETURN_SENTINEL
- [Phase 52]: Halt skips HALTED when an interrupt is already pending (true immediate return); gbl_cpu_wait_halted remains the wake authority for an externally HALTED machine
- [Phase 52]: The CpuSet executor body is byte-identical behind the new per-service dispatcher; only the planner tag assignment is added, proven by cpu.hle, cpu.hle.irq, and cpu.hle.determinism
- [Phase 52]: The parity gate PLANNERS mapping is deferred to plan 52-03; 52-01 changes the halt tag by design and its verify scope excludes the parity gate
- [Phase 52]: IntrWait completion is the guest 16-bit flag word at 0x03007FF8, never IF; the post-sampler check clears matched bits and the wait state before decode
- [Phase 52]: IME=1 is committed through a 16-bit data slot so the time preview agrees; the HALT wait is gated on IntrWait serviceability (CPSR.I, IME, pipeline) to reach WAIT_TIMEOUT instead of spinning
- [Phase 52]: test_hle_wait_state_helpers uses two assertions: a fresh load must be direct-start, and a wait-state change must break direct-start, canonical equality, and the digest at once
- [Phase 52]: The parity gate fixes a planner mismatch by correcting the registry tag, never by relaxing the gate
- [Phase 52]: Contract return text records only implemented wait behavior; evidence ceiling, identity, encodings, kind, and SWI numbers stay unchanged
- [Phase 52]: Profile narrative keeps the six-token provider list and pinned BIOS boot state table, naming cpufastset as the sole remaining registered-but-unimplemented service
- [Phase 53]: CpuFastSet always transfers 32-bit units: count = r2 & 0x001FFFFF, bit-24 fill, no bit-26, and the count rounds up to a multiple of eight words
- [Phase 53]: Count 0 and a rounded 32-bit-wrapped source span below 0x02000000 are a named terminal stop (hle-cpufastset-guard) that sets Z and writes nothing; r0/r1 advance, r2 is preserved, r3 is unspecified
- [Phase 53]: The CpuSet planner/executor body stays byte-identical; CpuFastSet uses a deliberate duplicated executor loop
- [Phase 53]: The count-12 copy test seeds sixteen source words and asserts the full sixteen-word rounded write, making the documented four-word overshoot observable
- [Phase 53]: The bit-26 test reuses the count-1 copy with bit 26 set and asserts the identical eight-word transfer and 20-cycle charge
- [Phase 53]: The CpuSet isolation test seeds a word past the count-2 destination and asserts it is untouched, proving the CpuFastSet decode did not leak
- [Phase 53]: The contract keeps identity fields pinned and only parameters, guard, and return describe implemented behavior
- [Phase 53]: The owned CpuFastSet ROM uses count 1 so the eight-word rounding is exercised end to end; the guest verifies destination word 0 and rounded word 7 for both copy and fill
- [Phase 53]: CpuFastSet source data sits at 0x1E0, not CpuSet's 0x1B8, because the smaller budget cannot hold two SWIs, four comparisons, and their literals
- [Phase 53]: The evidence manifest keeps its single fixture object; only cpu.hle.cpufastset and hle.runner.cpufastset are added
- [Phase 53]: The installed/moved runner re-runs owned-hle-cpufastset.gba under the installed agb-hle profile, asserting the full provider and case 4802, with a mask-0 control that stops no-bios-swi
- [Phase 54]: capture_epoch increments once per complete 160-row publish transition and is zero on fresh/reset state; frame_epoch semantics untouched
- [Phase 54]: capture_epoch is covered by gbl_test_ppu_equal, both state digests, and the phase10-preview-publish-epoch-accepted mutation so an ignored field fails
- [Phase 54]: Phase 54-05: recorded the measured Golden Sun agb-hle v2 HARNESS_FAIL/cpu-time-refused outcome verbatim; did not infer a guest next stop
- [Phase 54]: Phase 54-05: pinned every fixed and observed replay value after observation; no gate check was relaxed to match
- [Phase 54]: Phase 54-05: raw result JSON and trace stay in ignored local evidence; the tracked record omits the ROM and input digests
- [Phase 54]: Phase 54-02: gamebloke_hle maps empty/unset/none to mask 0 and agb-hle to GBL_HLE_SERVICE_MASK_ALL; any other non-empty value refuses the load with fixed text and destroys the machine
- [Phase 54]: Phase 54-02: the reset re-apply runs after the terminal-flag clear so a refusal's sticky flag survives; copy/delivery stay byte-identical and the frame-observation marker is the freshness authority
- [Phase 54]: Phase 54-03: the HLE session consumer (v2/v0 option, reset, hold-A) landed whole in Task 1, so Tasks 2-3 are gate/oracle/controls-only; freshness is judged only from the frame-observation marker
- [Phase 54]: Phase 54-03: the input proof compares the final frame hash across enabled no-input vs held reports; the input-disabled control must keep its final hash, and the offline twin proves all 29 judge rules can fail
- [Phase 54]: Phase 54-04: the owner-run permitted-host session is deferred by owner decision; 54-OWNER-SESSION.md stays status: blocking-human with <owner fills> placeholders, no presentation/playability/real-time claim is made, and HLE-25 remains an open blocking-human gate
- [Phase 54]: Phase 54-06: the HLE controls twin repeats the Arkanoid doc_claim_check pattern so both lanes scope, fragment-check, ceiling-check, and overclaim-check the same way
- [Phase 54]: Phase 54-06: registration parity reads tests/core.cmake and tests/ci_gates.cmake and fails a synthetic removed-name copy with registration-missing; HLE-25 stays open blocking-human
- [Phase 55]: Header rate summary uses the plain core variant of the core-pcm series; the body table reports every measured variant
- [Phase 55]: Report the exact derived 59.7275 Hz and name 59.737 Hz nominal; keep characterization-only with no threshold or cross-workload delta
- [Phase 55]: Added the missing diagnostics.native.boot_state row to all three diagnostics inventories as a Rule 3 blocking fix
- [Phase 55]: jsmolka: reported ARM 91 / Thumb 102 / Memory 13 as passed before a named profile stop at revision a7113b67e63f83a9b321696ddd7042ccfad6c881; not a full-suite pass, not a CI gate
- [Phase 55]: jsmolka: raised the local-only startup probe budget from 50 to 100 cycles because the bootstrap stack push completes at guest cycle 57 (Rule 3 blocking fix; no suite test, stop, or count changed)
- [Phase 55]: 55-03: the libfuturo conversion shares the Libretro adapter's expand5 and BGR555 extraction, writes R/G/B at stride 720/extent 115,200, and preserves the caller tail past 115,200
- [Phase 55]: 55-03: short source or capacity refuses by writing nothing and setting extent 0; libfuturo.rgb24 is registered for the ci and asan lanes with sorted gate,unit inventory rows
- [Phase 55]: 55-04: restored the Phase 21 archive from the gsd/v4.0-audio tip 614d1c10 (preflight verified), not a72dd49c
- [Phase 55]: 55-04: the local driver configures against an installed GameblokeCoreApi prefix so gamebloke::api resolves; convert.c stays pure and no libfuturo header or library is linked
- [Phase 55]: 55-04: recorded the actual libfuturo checkout HEAD 73bc0515 (the research/env 3ff0dae/34b77498 were stale) and re-confirmed LF_VIDEO_RGB24=2
- [Phase 55]: 55-05: the v15.0 ceiling names the exact six-service batch, the Phase 54 HARNESS_FAIL/cpu-time-refused outcome at 759,909 cycles with no recorded next stop and a valid frame at epoch 2, and the three Phase 55 local lanes
- [Phase 55]: 55-05: the gate imports phase49_evidence for the overclaim engine and copies phase54_replay for frontmatter/redaction; neither prior module is edited
- [Phase 55]: 55-05: the re-profile check requires guest-work counters only for status: measured, so a skipped-arm-toolchain-absent record is accepted without a counter table
- [Phase 55]: 55-05: registered gates.phase55.evidence.unit in the ci+hygiene block with the records label and sorted rows in both inventories; added __pycache__/*.pyc to .gitignore so the signature tree scan stays clean (Rule 3)
- [Phase 55]: Phase 55 close-out states the exact v15.0 evidence ceiling, keeps the agb v16 evidence, and makes no milestone-complete claim while HLE-25 remains blocking-human

### Pending Todos

None yet.

## Session Continuity

Last session: 2026-12-10T21:44:24.621Z
Stopped at: Phase 55 complete, ready to verify Phase 54
Resume file: None

## Operator Next Steps

- Owner: run the HLE-25 permitted-host RetroArch session, then run
  `/gsd-verify-work 54`; the milestone stays open until it passes.
- Next: `/gsd-audit-milestone` for v15.0 (do not declare the milestone complete
  while HLE-25 is open).
- Owner gates: real-time target and regression bar, libfuturo extension-request
  filing, and the Phase 54 replay filename policy question. The license and
  publication gate was resolved 2026-12-10 (Apache-2.0 `LICENSE`,
  `v0.1.0-alpha.1` prerelease).

## Deferred Verification

| Phase | State | Resume |
|-------|-------|--------|
| 54 | verification_deferred_human | /gsd-verify-work 54 |

Phase 54's automated verification passed (11/12 must-haves; 1336/1336
regression tests). The one open item is HLE-25, the owner-run RetroArch session
on a permitted macOS host; `54-OWNER-SESSION.md` remains `status: blocking-human`.
The phase is left at `human_needed` and is NOT marked complete until the owner
runs the session and `/gsd-verify-work 54` passes.
