# Phase 52: Halt and IntrWait/VBlankIntrWait - Context

**Gathered:** 2026-12-10
**Status:** Ready for planning

<domain>
## Phase Boundary

The wait services behave per the recorded specification: `Halt` reuses the existing
HALTED power state, and `IntrWait`/`VBlankIntrWait` wait on the guest-owned flag
word at `0x03007FF8` while the IRQ trampoline (Phase 51) runs the guest handler.
Per-service SWI planner dispatch replaces the hardcoded CpuSet planner so each
service gets its own plan/executor and `cpuset` stays byte-identical. This phase
does not implement `CpuFastSet` (Phase 53) or the visible session (Phase 54).

</domain>

<decisions>
## Implementation Decisions

### Halt (SWI 0x02)
- Map `Halt` to the existing `GBL_MACHINE_POWER_HALTED` state; wake on
  `(IE & IF) != 0` independent of `IME` and `CPSR.I`; return immediately if an
  interrupt is already pending; do not clear `IF`. — **Reversibility:** costly — the
  wake contract is observed by the guest and later services.
- Do not model `HALTCNT` (`0x04000301`) as a guest-writable register in this phase.

### IntrWait (SWI 0x04) and VBlankIntrWait (SWI 0x05)
- Preserve the caller's `CPSR.I`; do not set `IE`; force `IME=1` only.
- If `r0 != 0`, clear `flag_word & r1` at `0x03007FF8` (16-bit access) before
  waiting. If `r0 == 0` and `flag_word & r1 != 0`, clear those bits and return
  immediately.
- Otherwise set `HALTED` and let normal boundary IRQ sampling run. The Phase 51
  trampoline runs the guest handler, which acks `IF` and updates `0x03007FF8`,
  then returns.
- Insert the wait-completion check after IRQ sampling/handler return and before
  decode: if the flag word matches, clear those bits, clear the wait state, and
  continue; otherwise halt again.
- `VBlankIntrWait` is `IntrWait(1, 1)`.
- If the caller had `CPSR.I = 1`, the IRQ cannot be taken and the wait ends in a
  bounded timeout recorded as a named stop — matching the hardware hang rather
  than hiding it. — **Reversibility:** one-way — the wait semantics become the
  contract for every later game-loop service.

### Planner dispatch
- Replace the hardcoded CpuSet planner with per-service plan/executor dispatch;
  `cpuset` stays byte-identical. — **Reversibility:** costly — it changes the
  dispatch seam used by every service.

### Decided autonomously
- [Tests] Q: "How is the flag word seeded?" → Selected: "the synthetic handler increments a memory counter and stores the serviced halfword into 0x03007FF8" — cheap to undo: test-only. The pre-clear removes the serviced bit before the wait, so the store is equivalent to ORing the serviced bit into the flag word for this test.
- [Timeout] Q: "What bounds a hung wait?" → Selected: "the existing unit/cycle budget, surfaced as a named wait-timeout stop" — cheap to undo: internal policy.
- [VBlank] Q: "Separate service or wrapper?" → Selected: "VBlankIntrWait delegates to IntrWait(1,1)" — cheap to undo: internal code.

### Claude's Discretion
- Exact refusal-code names, the wait-completion helper name, and the test selector
  name, following existing conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/cpu.c`: the HALT wait (`gbl_cpu_wait_halted`), the boundary IRQ sampler,
  the HLE planner switch, and the Phase 51 IRQ trampoline.
- `src/hle_services.h`: `halt`, `intrwait`, `vblankintrwait` rows (currently
  planner tag `none`).
- `src/machine.c`: IF/IE/IME and the power state.
- `tests/state_check.h`, `tests/core.cmake`, `tests/inventory/ci.txt`,
  `contracts/hle-evidence.json` for test registration.

### Established Patterns
- Plan at decode, execute at commit; every branch gated on the HLE mask so mask 0
  stays byte-identical.
- Named terminal stops; the guest handler owns `IF` and the flag word.
- One canonical local lane: `cmake --workflow --preset ci`.

### Integration Points
- The Phase 51 trampoline runs the handler during the wait; this phase adds the
  wait state and completion check around it.
- Phase 54's visible session depends on the game loop reaching a frame.

</code_context>

<specifics>
## Specific Ideas

- `.planning/research/v15.0-first-visible-session/SUMMARY.md` is authoritative.
  Its "Corollary conflict: IntrWait and CPSR.I" section is the binding design:
  preserve `CPSR.I`, do not set `IE`, force `IME=1`, wait on `0x03007FF8`.

</specifics>

<deferred>
## Deferred Ideas

- `HALTCNT` as a guest-writable register; nested IRQ support; SVC/System-mode
  modeling.

</deferred>
