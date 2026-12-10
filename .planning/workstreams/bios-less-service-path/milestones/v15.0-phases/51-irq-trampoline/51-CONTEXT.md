# Phase 51: IRQ Trampoline - Context

**Gathered:** 2026-12-10
**Status:** Ready for planning

<domain>
## Phase Boundary

When the IRQ HLE capability is enabled, an accepted boundary IRQ enters IRQ mode,
saves the BIOS-specified register frame, dispatches to the guest handler at
`0x03007FFC`, and returns through a readable sentinel to the interrupted
instruction — without acknowledging `IF`, writing the flag word, or installing a
default handler. This phase does not implement the wait services (`Halt`,
`IntrWait`, `VBlankIntrWait`) or `CpuFastSet`; those are Phases 52-53. With the
IRQ bit clear, the existing `no-bios-irq` stop must remain byte-identical.

</domain>

<decisions>
## Implementation Decisions

### Entry contract
- Trigger only when the IRQ HLE bit is set and a boundary IRQ is accepted
  (`IF & IE != 0`, `IME = 1`, `CPSR.I = 0`). With the bit clear, keep the current
  `GBL_CPU_STOP_IRQ_NO_BIOS` path byte-identical. — **Reversibility:** costly — the
  IRQ entry contract is observed by the runner result and the later wait services.
- Charge the project-selected entry cost exactly once through the internal bus.
- Enter IRQ mode: `SPSR_irq = CPSR`, `CPSR.I = 1`, `CPSR.T = 0` (ARM state).
- Save exactly `{r0-r3, r12, lr}` (24 bytes) to the IRQ stack via the normal bus
  write path. Do not save `r4-r11`. — **Reversibility:** costly — the saved-frame
  shape is part of the guest-visible contract.
- Preserve the interrupted return address (`next + 4`) in the pushed frame; set
  `LR_irq` to the HLE return sentinel. Never derive the resume address from the
  sentinel value.
- Read the handler pointer at `0x03007FFC`; validate it: word-align, force ARM
  state (ignore bit 0), require a fetchable region (EWRAM, IWRAM, ROM). Zero,
  BIOS/unused, I/O, unaligned, or unmapped pointers are a named terminal HLE stop
  with a distinct reason — never a jump to `0x0`. — **Reversibility:** costly — it
  fixes the handler-pointer policy for the guest.

### Must-nots
- The trampoline must NOT read or acknowledge `REG_IF`, write `0x03007FF8`, set
  `IME`/`IE`, install a default handler, clear `IF` on wake, or perform per-frame
  handler work. The guest handler owns `IF` acknowledgement and the flag word. —
  **Reversibility:** one-way — a trampoline that services interrupts would encode
  wrong BIOS semantics into every later phase.

### Return contract
- Intercept the sentinel and `sentinel - 4` (accept `BX LR`, `POP {pc}`,
  `LDMFD sp!, {...,pc}`, `SUBS PC, LR, #4`).
- On interception: pop `{r0-r3,r12,lr}`, restore `CPSR` from `SPSR_irq`, set
  `PC = popped LR - 4` (the interrupted instruction), clear the pipeline, and clear
  the active flag. Gate every sentinel check on the IRQ bit and the active state.
- Place the sentinel in a readable, word-aligned reserved region so the handler's
  return branch refill succeeds.
- Nested/re-entrant IRQs: refuse a second entry with a named terminal stop rather
  than implement a nested stack in this phase. — **Reversibility:** costly — the
  nested policy is observable.

### Boot state and SP_irq
- Phase 50 supplies the project-selected `SP_irq=0x03007FA0` boot state; keep the
  frame push and do not skip it to dodge a zero stack. If the boot state is absent,
  the push must fault into a named stop, not write to `0xFFFFFFxx`.

### Decided autonomously
- [Tests] Q: "Which return forms to test?" → Selected: "all four documented forms plus the sentinel-4 variant" — cheap to undo: test-only.
- [Sentinel] Q: "Where does the sentinel live?" → Selected: "a readable word-aligned reserved address, recorded in the phase record" — cheap to undo: internal constant.
- [Pointer guard] Q: "How are pointer classes tested?" → Selected: "table-driven unit cases for zero/BIOS/I-O/unaligned/unmapped plus ROM/IWRAM positives" — cheap to undo: test-only.

### Claude's Discretion
- Exact sentinel address, refusal-code names, and the internal unit kind name, as
  long as they follow the existing stop-reason and refusal conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/cpu.c`: `gbl_cpu_prepare_exception`, `gbl_cpu_enter_exception`,
  `GBL_CPU_STOP_IRQ_NO_BIOS`, the decode-time HLE planner switch, and the HALT wait.
- `src/hle_services.h`: the six-row service table with the `irq` row.
- `src/machine.c`: `gbl_machine_apply_hle_boot_state` and the mask setter.
- `runner/run.c`: stop-reason mapping and the HLE mask install.

### Established Patterns
- Plan at decode, execute at commit; every branch gated on the HLE mask so mask 0
  stays byte-identical.
- Named terminal stops with distinct reasons; no silent success.
- One canonical local lane: `cmake --workflow --preset ci`.

### Integration Points
- IRQ eligibility/entry (Phase 8) → HLE IRQ unit → handler dispatch → sentinel
  epilogue → resume at the interrupted instruction.
- The wait services in Phase 52 will depend on this trampoline running the guest
  handler.

</code_context>

<specifics>
## Specific Ideas

- `.planning/research/v15.0-first-visible-session/SUMMARY.md` is the authoritative
  source. Its "Recommended trampoline contract" section is the binding design; the
  conflict resolution favors FEATURES/PITFALLS (no `IF` ack, no flag-word write).

</specifics>

<deferred>
## Deferred Ideas

- Nested IRQ support with a bounded trampoline stack; SVC/System-mode modeling.

</deferred>
