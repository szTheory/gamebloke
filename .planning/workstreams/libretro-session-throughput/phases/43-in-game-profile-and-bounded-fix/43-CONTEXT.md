# Phase 43: In-Game Profile and Bounded Fix - Context

**Gathered:** 2026-12-05
**Status:** Ready for planning

<domain>
## Phase Boundary

A new, non-owner-pinned local harness samples the patched Arkanoid in-game window (at least 3 s of guest time, two or more captures), binds each capture to the receipt and driver digest, and a decision record names the top leaves and promotes or stops against the 20% leaf bar. If a leaf is promoted, one bounded change per leaf keeps guest cycles and digests identical, with at least 6 matched Release pairs reporting the spread, scoped to this fixture, host and profile. If no leaf clears the bar or it does not repeat across captures, the phase ends at the decision record ("no cheap win") with no code change and PROF-03 recorded as not triggered. CI stays characterization-only (PROF-04).

</domain>

<decisions>
## Implementation Decisions

### Decided autonomously
- [Harness] Q: "Repurpose tests/gates/phase36_profile.py?" -> Selected: "No; new tests/gates/phase43_profile.py, stdlib only, may import helpers by copy of small ideas but not edit phase36 or any OWNER_FILES entry" - phase36 is owner-pinned to the title workload (roadmap criterion 1)
- [Workload] Q: "Which driver and window?" -> Selected: "Reuse the Phase 41 rkanoid_measure core variant and the Phase 40 schedule, extended to a deadline giving at least 3 s of guest time after IN_GAME (about 50.3M cycles); a longer run is a new argument, not a driver rewrite unless the driver caps epochs (MEASURE_EPOCH_MAX 31)" - the cap may force a small driver option; keep it additive
- [Sampler] Q: "Profiler?" -> Selected: "macOS sample(1) on the driver process, as Phase 36 did, 1 ms interval, per-capture raw output kept in ignored private storage, only digests and the leaf table in tracked records" - no new dependency
- [Receipt] Q: "How is a capture bound?" -> Selected: "Each capture record carries image sha256, driver binary sha256, schedule/events digests, guest-work fields (cycles, instructions, frame/RAM digest) equal across captures, and the sample report's executable/UUID identity" - follows Phase 36/41 binding practice
- [Decision] Q: "Leaf definition and bar?" -> Selected: "Leaf = exclusive (self) samples per symbol after merging threads of the driver; promote only if a leaf is at least 20 percent of sampled time in every capture (repeat across 2+ captures); otherwise stop" - matches ROADMAP stop rule and v11 evidence bar
- [Decision] Q: "Where is the decision record?" -> Selected: "43-DECISION.md in the phase dir with a machine-checkable header (verdict: promote|no-cheap-win, leaves table, capture digests) validated by a hermetic unit test in CI; raw captures stay private" - tracked record has no host paths or game bytes
- [Fix] Q: "Bounded fix rules if promoted?" -> Selected: "One change per promoted leaf in its own commit; guest cycles, retired instructions, frame digest and RAM digest must be identical before and after; at least 6 matched ABBA Release pairs reporting median and spread; claim names fixture, host, profile only" - from PROF-03
- [CI] Q: "CI additions?" -> Selected: "Only hermetic unit tests of the harness and decision-record validator (no private evidence, no speed threshold)" - PROF-04
- [Research amendment 2026-12-05] Q: "Which receipt does PROF-01 bind to?" -> Selected: "A new Phase 43 receipt binding the rebuilt driver digest, image digest, schedule and guest-work fields; the Phase 41 measurement.json binds the old driver" - local-only receipt
- [Research amendment] Q: "Driver epoch cap?" -> Selected: "Additive raise of MEASURE_EPOCH_MAX (e.g. 255) and --last-epoch 190 (about 3.19 s guest time); Phase 41 default window unchanged" - one-line additive change
- [Research amendment] Q: "Menu epochs in the sampled window?" -> Selected: "Accepted (about 3 percent) and stated in the record" - labelled limitation
- [Research amendment] Q: "Two leaves, how many changes?" -> Selected: "One commit and one matched A/B series per promoted leaf; the second leaf only after the first is measured and merged-in locally" - bounded per PROF-03
- [Research amendment] Q: "Is digest equality enough to accept a fix?" -> Selected: "No: also require identical cycles and retired instructions, the core-pcm digest on the long window, the Phase 41 window and witness cross-check, and the full CTest suites" - research found the guest idles on a static screen
- [Research amendment] Q: "CI registration coupling?" -> Selected: "Update ROW_AFTER in test_phase41_measure.py with the new inventory row in the same commit and avoid the literal phase41 token in new cmake" - existing test constraints

### Claude's Discretion
Names of files, JSON field names and test names follow the Phase 41 measure script conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- tests/witness/rkanoid_measure.c and tests/gates/phase41_measure.py (+ test_phase41_measure.py): in-game measurement driver, matched pairs, receipt validation
- tests/gates/phase36_profile.py: sample(1) capture, call-graph parser, identity binding (title workload, owner-pinned; do not edit)
- tests/gates/rkanoid_witness_oracle.cmake and tests/witness/rkanoid-witness-facts.txt: schedule constants
- Phase 42 libretro session gate: reported in-game ratio about 0.10x real time on this host

### Established Patterns
- Raw evidence under ignored private/; tracked records carry digests only
- Python run with -B; hermetic unit tests registered in tests/ci_gates.cmake

### Integration Points
- tests/ci_gates.cmake for the unit test registration
- docs/verification.md in-game measurement section for the profile section

</code_context>

<specifics>
## Specific Ideas

v11 gained +73% from one _platform_memmove copy in gbl_preview_advance_to; v12 found PCM capture costs about 17-20% of plain elapsed time (capture variants are not the plain workload and are out of scope unless the plain profile shows them).

</specifics>

<deferred>
## Deferred Ideas

- CI speed threshold (needs hosted variance evidence)
- Hosted-runner profile

</deferred>
