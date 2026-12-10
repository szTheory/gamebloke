# Phase 53: CpuFastSet and Runner/Result/Evidence Integration - Context

**Gathered:** 2026-12-10
**Status:** Ready for planning

<domain>
## Phase Boundary

`CpuFastSet` (SWI 0x0C) lands with its own decode and register policy, and the
batch's evidence is integrated end to end through owned synthetic service ROMs,
evidence rows, public CI, and an installed-consumer/relocation check — all with
owned synthetic content only. This phase does not change the wait services
(Phase 52) or build the visible session (Phase 54).

</domain>

<decisions>
## Implementation Decisions

### CpuFastSet decode
- Always 32-bit; `count = r2 & 0x1FFFFF` (21-bit word count); bit 24 selects
  fixed-source fill; there is no bit-26 datasize bit. — **Reversibility:** costly —
  the decode is a guest-visible contract.
- GBA rounds the count up to a multiple of 8 words, so a count of 12 writes 16
  words and may overshoot the destination by up to 7 words; document the overshoot.
- Abort on count 0. Guard the rounded, 32-bit-wrapped source span against the
  BIOS/unused region below `0x02000000`; evaluate the guard on the rounded span.
- Register effects: `r0`/`r1` advance, `r2` preserved; `r3` is unspecified (do not
  pin a value beyond the recorded policy). — **Reversibility:** one-way — the
  register/guard semantics become the service contract.

### Planner and evidence
- Give `CpuFastSet` its own planner/executor; `cpuset` stays byte-identical.
- Owned synthetic service ROMs and evidence rows cover the batch in public CI,
  with a mask-0 control.
- An installed-consumer/relocation check proves the profile and claim survive
  install.
- Public CI uses only owned synthetic content — no BIOS bytes, save files, or
  private content.

### Decided autonomously
- [Tests] Q: "How is the rounded-count overshoot tested?" → Selected: "seed the words beyond the logical destination and assert the documented overshoot write" — cheap to undo: test-only.
- [Guard] Q: "Guard on start or rounded end?" → Selected: "guard the rounded, 32-bit-wrapped source span" — cheap to undo: internal policy.
- [Evidence] Q: "New fixture or reuse?" → Selected: "one owned synthetic CpuFastSet ROM in the existing component; no new dependency" — cheap to undo: test-only.

### Claude's Discretion
- Exact refusal-code names, the evidence-row ID, and the test selector name,
  following existing conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/cpu.c`: the per-service planner dispatcher and the CpuSet plan/executor
  (the closest analog for a memory-copy service).
- `src/hle_services.h`: the `cpufastset` row (currently planner tag `none`).
- `contracts/hle-evidence.json`, `tests/inventory/ci.txt`, `tests/core.cmake` for
  evidence and test registration.
- The installed-consumer/relocation check and the owned synthetic ROM component.

### Established Patterns
- Plan at decode, execute at commit; every branch gated on the HLE mask so mask 0
  stays byte-identical.
- Named terminal stops; the guard writes nothing on refusal.
- One canonical local lane: `cmake --workflow --preset ci`.

### Integration Points
- Registry → planner → executor → runner result/evidence → CI/installed consumer.
- Phase 54's visible session depends on the batch being integrated.

</code_context>

<specifics>
## Specific Ideas

- `.planning/research/v15.0-first-visible-session/SUMMARY.md` is authoritative for
  the CpuFastSet decode (32-bit, 8-word rounding, guard span, count-0 abort) and
  the anti-feature of reusing CpuSet's bit-26 decode.

</specifics>

<deferred>
## Deferred Ideas

- LZ77, Div, Sqrt, affine BIOS services; `HALTCNT` as a writable register.

</deferred>
