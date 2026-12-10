---
phase: 51-irq-trampoline
reviewed: 2026-12-10T10:33:35Z
depth: standard
files_reviewed: 13
files_reviewed_list:
  - contracts/hle-evidence.json
  - contracts/hle-services.json
  - docs/profile-agb-hle.md
  - include/gamebloke/gamebloke.h
  - runner/run.c
  - src/cpu.c
  - src/hle_services.h
  - tests/core.cmake
  - tests/cpu_test.c
  - tests/gates/test_hle_parity.py
  - tests/inventory/ci.txt
  - tests/runner_test.c
  - tests/state_check.h
findings:
  critical: 1
  warning: 4
  info: 3
  total: 8
  necessity: 0
status: issues_found
---

# Phase 51: Code Review Report

**Reviewed:** 2026-12-10T10:33:35Z
**Depth:** standard
**Files Reviewed:** 13
**Status:** issues_found

## Summary

The phase adds the `hle:irq` boundary trampoline: entry planning/validation, the
IRQ frame save, the readable sentinel epilogue, nested-entry refusal, the
`hle-service-not-implemented` dispatch stop, the provider-list parser, and the
registry/parity/profile boot-state contracts. The existing gates and unit tests
pass (`cpu.hle.irq`, `cpu.boot_state`, `hle-runner`, `hle.nc.*`,
`profile.lint.agb-hle`, `gates.hle.parity.unit`), and the mask-0/no-BIOS path is
preserved.

The review found one confirmed BLOCKER in the entry stack guard: it validates
only the frame's first and last word *regions*, so a guest-controlled `SP_irq`
can place the 24-byte frame over the reserved IWRAM tail and overwrite the flag
word at `0x03007FF8` and the handler pointer at `0x03007FFC`. This directly
violates the phase's "must not write `0x03007FF8`" constraint and was reproduced
against the built library. Three additional correctness/robustness warnings and
three informational items follow.

## Critical Issues

### CR-01: IRQ frame guard accepts spans that overwrite the reserved IWRAM tail (`0x03007FF8`, `0x03007FFC`)

**File:** `src/cpu.c:2672-2677` (guard), `src/cpu.c:2778-2792` (stack check), `src/cpu.c:2811-2822` (frame writes)

**Issue:** `gbl_cpu_hle_irq_frame_region_valid` only checks that the frame's first
word and `sp_irq - 4` resolve to `GBL_BUS_REGION_EWRAM` or
`GBL_BUS_REGION_IWRAM`. `gbl_bus_region_for_address` maps the entire
`0x03000000-0x03FFFFFF` range to IWRAM, and `gbl_bus_write` masks the address with
`GBL_IWRAM_MASK` (`0x7FFF`). Consequently a guest-chosen `SP_irq` whose frame
lands on the physical IWRAM tail passes the guard, and the six frame stores
overwrite the reserved words:

- `frame_base + 16 == 0x03007FF8` (flag word) when `SP_irq` is `0x03007FFC` or
  `0x03008000`, or any mirrored address whose physical offset is in the tail.
- `frame_base + 20 == 0x03007FFC` (handler pointer) when `SP_irq` is
  `0x03008000` (or a mirror), silently replacing the next IRQ dispatch target.

The handler runs in IRQ mode and owns the banked `r13`; the sentinel epilogue
then writes `SP_irq = old + 24`, so a handler that moves `SP_irq` can make the
*next* entry land on the reserved tail. This is exactly the hostile-stack case
the guard exists to contain, and it breaks the profile's "does not write
`0x03007FF8`" claim.

**Reproduction (built `libgamebloke_core.a`, `SP_irq = 0x03008000`, one accepted
boundary IRQ, handler word `0x02000000`, flag word seeded `0xDEADBEEF`):**

```text
flag_before=deadbeef flag_after=55555555  handler_before=02000000 handler_after=08000004
flag word written by trampoline? YES
```

`0x55555555` is the saved `r12` and `0x08000004` is the saved return address,
proving the entry wrote both reserved words.

**Fix:** Validate the *physical* IWRAM byte offsets of the whole 24-byte span,
not just its endpoints. For an IWRAM frame, reject when any word's
`address & GBL_IWRAM_MASK` intersects the reserved tail
`[0x7FF4, 0x7FFF]` (sentinel, flag word, handler pointer). A sufficient rule is
`(frame_base & 0x7FFF) + 24 <= 0x7FF4` for the IWRAM portion (EWRAM frames have
no reserved words). Add regression cases with `SP_irq` `0x03007FFC`,
`0x03008000`, and a mirrored address such as `0x03FFFFFC`.

```c
/* after computing frame_base, before scheduling writes */
if (gbl_bus_region_for_address(frame_base) == GBL_BUS_REGION_IWRAM) {
    const uint32_t physical = frame_base & UINT32_C(0x7FFF);
    if (physical + UINT32_C(24) > GBL_HLE_IRQ_RETURN_SENTINEL -
                                         UINT32_C(0x03000000)) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_IRQ_STACK_INVALID;
        return true;
    }
}
```

## Warnings

### WR-01: Sentinel epilogue trusts a handler-controlled `SP_irq`

**File:** `src/cpu.c:2865-2901`

**Issue:** `gbl_cpu_plan_hle_irq_return` reads six words from
`cpu->irq_r13_14[0]` with no alignment or region validation. Unlike the entry
path, a handler-corrupted IRQ SP can make the epilogue read BIOS/I/O/unmapped
open-bus bytes, restore `r0-r3/r12/r14` to open-bus values, set
`SP_irq = sp_irq + 24` (possibly wrapping), and resume at
`results[5] - 4` (arbitrary). An unaligned `SP_irq` also produces unaligned
word reads. The entry guard is defeated by a handler that simply moves SP before
returning through the sentinel; the failure surfaces later as an unrelated
`INVALID_CPU_STATE`/`BUS_ERROR` stop rather than a named IRQ stop.

**Fix:** In the sentinel gate, require `SP_irq` to be 4-aligned and the six-word
span to lie entirely in EWRAM/IWRAM and outside the reserved tail, otherwise
stop with a named reason (reuse `GBL_CPU_STOP_HLE_IRQ_STACK_INVALID` or add a
return-stack reason). Add a test that corrupts `SP_irq` between the handler and
the epilogue.

### WR-02: Direct frame-pop return bypasses the sentinel epilogue

**File:** `src/cpu.c:2811-2822` (frame stores return address in the LR slot), `src/cpu.c:5485-5503` (gate keys only on `execution_address`)

**Issue:** The entry frame stores `return_address = next_instruction_address + 4`
in the LR slot and puts the sentinel only in the live `LR_irq`. A handler that
returns by popping the entry frame directly — the natural
`LDMFD sp!, {r0-r3,r12,pc}` (or `...pc}^`) over the saved frame — loads `A + 4`
into PC, which is neither the sentinel nor sentinel-4, so the gate never fires.
Observed with a probe:

```text
LDMFD sp!,{r0-r3,r12,pc}  : exec=08000004 cpsr=00000092 active=1
LDMFD sp!,{r0-r3,r12,pc}^ : exec=08000004 cpsr=0000001f active=1
BX LR (control)           : exec=08000000 cpsr=0000001f active=0
```

The interrupted instruction at `A` is skipped, `irq_trampoline_active` stays set
(so the next accepted IRQ is refused as nested), and without `^` the CPU stays
in IRQ mode. `contracts/hle-services.json` lists `LDMFD sp!, {...,pc}` as an
intercepted return form; the tests only cover the push-then-pop variant that
pops the sentinel, so this form is untested.

**Fix:** Keep the sentinel in the frame's LR slot and store the real resume
address in a CPU field used by the epilogue, or intercept an LDM-to-PC that
loads the IRQ frame. Add a test using the direct frame-pop form.

### WR-03: Sentinel gate clears the CPU pipeline before preflight, so a refusal mutates machine state

**File:** `src/cpu.c:5490-5503`

**Issue:** The gate clears `pipeline[0].valid`/`pipeline[1].valid` before
`gbl_cpu_build_time_operations`, preflight, and trace preflight. If any of those
refuse (cycle budget, time refusal, trace capacity), the run returns with the
pipeline already cleared even though the unit was not executed. `gbl_cpu_run`'s
contract states the machine is unchanged for a trace-exhausted unit. The clear
is also redundant: `asynchronous_irq = true` already skips the boundary sampler,
and the epilogue commit clears the pipeline again.

**Fix:** Remove the pipeline clear from the gate (or move it to the committed
epilogue branch), so refusals leave the pipeline untouched.

### WR-04: Boot-state apply hardcodes IWRAM offsets instead of the pinned constants

**File:** `src/machine.c:5982-5989` (cross-file call site of the in-scope `gbl_machine_apply_hle_boot_state` declaration)

**Issue:** The flag word and handler pointer are cleared with literal indices
`0x7FF8..0x7FFF`, while the trampoline reader uses
`GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS - 0x03000000` and the parity gate pins the
constants to `profiles/agb-hle.json`. If a constant changes, the clear and the
read disagree and the parity gate cannot catch it because it never compares
`src/machine.c` to the constants.

**Fix:** Compute both offsets from the `GBL_HLE_BOOT_*` constants (or add a
shared helper), and extend the parity gate to compare the machine clear offsets
to the pinned constants.

## Info

### IN-01: Sentinel epilogue trace records use `instruction_address = 0`

**File:** `src/cpu.c:2865-2901`, `src/cpu.c:5956-6011`

**Issue:** `gbl_cpu_plan_hle_irq_return` never sets `unit->instruction_address`,
so the six `GBL_TRACE_BUS` records for the frame reads carry address/opcode `0`,
making the epilogue's reads hard to attribute in a trace.

**Fix:** Set `unit->instruction_address` to the sentinel (or the interrupted
address) when planning the epilogue.

### IN-02: Return-address overflow is reported as `hle-irq-stack-invalid`

**File:** `src/cpu.c:2787-2791`

**Issue:** The `gbl_cpu_address_add(next_instruction_address, 4, ...)` failure
(wrap at the 4 GiB boundary) is folded into the stack-invalid stop, conflating a
return-address overflow with an invalid IRQ stack span.

**Fix:** Use a distinct reason or document the mapping.

### IN-03: Clearing the IRQ mask while the trampoline is active wedges the sentinel gate

**File:** `src/cpu.c:5490-5494`

**Issue:** The gate requires `(machine->hle_service_mask & GBL_HLE_SERVICE_IRQ)
!= 0`. If a host calls `gbl_machine_set_hle_services` between runs to clear the
IRQ bit while `irq_trampoline_active` is set, the gate no longer fires and the
CPU executes the sentinel word as code in IRQ mode with the active flag stuck.

**Fix:** Gate on `irq_trampoline_active` alone, or refuse clearing the IRQ bit
while a trampoline is active.

---

_Reviewed: 2026-12-10T10:33:35Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
