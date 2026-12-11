# Phase 51: IRQ Trampoline - Research

**Researched:** 2026-12-10
**Domain:** GBA BIOS HLE IRQ dispatcher / trampoline inside a deterministic C17 emulator core
**Confidence:** HIGH for the existing code paths (read directly this session); MEDIUM for the project-selected trampoline design (specification-based, no primary-source HLE contract)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Entry contract**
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

**Must-nots**
- The trampoline must NOT read or acknowledge `REG_IF`, write `0x03007FF8`, set
  `IME`/`IE`, install a default handler, clear `IF` on wake, or perform per-frame
  handler work. The guest handler owns `IF` acknowledgement and the flag word. —
  **Reversibility:** one-way — a trampoline that services interrupts would encode
  wrong BIOS semantics into every later phase.

**Return contract**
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

**Boot state and SP_irq**
- Phase 50 supplies the project-selected `SP_irq=0x03007FA0` boot state; keep the
  frame push and do not skip it to dodge a zero stack. If the boot state is absent,
  the push must fault into a named stop, not write to `0xFFFFFFxx`.

### Claude's Discretion
- Exact sentinel address, refusal-code names, and the internal unit kind name, as
  long as they follow the existing stop-reason and refusal conventions.

### Deferred Ideas (OUT OF SCOPE)
- Nested IRQ support with a bounded trampoline stack; SVC/System-mode modeling.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-14 | When the IRQ HLE bit is set and a boundary IRQ is accepted, the machine enters IRQ mode, pushes `{r0-r3,r12,lr}` to the IRQ stack, loads the ARM handler at `0x03007FFC`, and returns through a sentinel; with the bit clear, the `no-bios-irq` stop remains byte-identical. | New asynchronous `GBL_CPU_UNIT_HLE_IRQ` planned at the boundary sampler (`src/cpu.c:5414-5453`), executed in the normal data-slot/fetch path; new `GBL_CPU_UNIT_HLE_IRQ_RETURN` epilogue; mask-0 control. |
| HLE-15 | The trampoline does not acknowledge `IF`, does not write `0x03007FF8`, does not set `IME` or `IE`, and does not install a default handler; the guest handler owns those effects. | Entry unit only touches SPSR/CPSR, IRQ-bank LR/SP, and the pushed frame; no I/O register access. Negative tests with a no-op handler and a handler that reads/acks `IF`. |
| HLE-16 | Handler pointers that are zero, in BIOS/unused/I-O space, unaligned, or unmapped produce a named terminal HLE stop with a distinct reason; all four documented return forms are intercepted; a nested entry is refused or bounded with a named stop. | Plan-time pointer validation via `gbl_bus_region_for_address`; new stop reasons; sentinel check accepts `sentinel` and `sentinel - 4`; active-flag nested refusal. |
| HLE-17 | Unit tests cover the trampoline matrix (four return forms, pointer classes, Thumb bit, nested policy) and a mask-0 negative control; trace and instruction counts remain stable. | New `CPU_TEST_GROUP` in `tests/cpu_test.c`, registered in `tests/core.cmake` and `tests/inventory/ci.txt`; asynchronous units never retire; trace record assertions. |
</phase_requirements>

## Project Constraints (from CLAUDE.md / AGENTS.md)

- **Rights:** no Nintendo BIOS bytes, no BIOS disassembly, no commercial ROM/save content in source control or public CI. The local `private/owner-roms/gba_bios.bin` authorization is runtime-input only; it does not authorize disassembly or HLE derivation. Public CI uses only owned synthetic fixtures.
- **One canonical machine:** extend the existing `src/cpu.c` machine; do not fork a second core or compile a second module.
- **Plan at decode, execute at commit:** every new branch must be gated on the HLE mask so mask 0 stays byte-identical.
- **Evidence honesty:** service identity is `secondary-source-qualified`; timing/cycle choices are project-selected; no Nintendo BIOS equivalence, compatibility, accuracy, playability, or real-time claim.
- **Verification:** zero owner UAT for machine-checkable behavior; use the canonical local lane `cmake --workflow --preset ci`; give each new gate a meaningful negative control; missing/skipped checks must be visible.
- **Paths:** plan artifacts use repo-relative paths, never an absolute home path.

## Summary

Phase 51 replaces the single `GBL_CPU_STOP_IRQ_NO_BIOS` terminal stop with an asynchronous HLE IRQ trampoline, but only when the `GBL_HLE_SERVICE_IRQ` mask bit (bit 5) is set. The existing boundary sampler already computes the complete acceptance predicate (`IF & IE`, `IME`, `CPSR.I`) and the interrupted instruction address; it currently schedules `GBL_EXCEPTION_IRQ`, which enters IRQ mode and then deliberately stops before the vector fetch. The HLE path must instead enter IRQ mode, push the 24-byte BIOS frame through the normal bus write path, load the guest handler from `0x03007FFC`, run it, and intercept its return at a readable sentinel.

The cleanest fit with the existing interpreter is **two new asynchronous unit kinds**: `GBL_CPU_UNIT_HLE_IRQ` (entry) and `GBL_CPU_UNIT_HLE_IRQ_RETURN` (epilogue). Both use the existing time-operation/preflight machinery, so the entry cost, the six frame writes, the handler refill, and the six epilogue reads are all charged through the canonical time authority exactly once. Both are marked `asynchronous`, so neither retires a guest instruction or emits an instruction trace record. The only state change outside the unit machinery is a new `irq_trampoline_active` boolean in `gbl_cpu_state`, which gates the nested refusal and the sentinel check.

The sentinel must be readable and word-aligned because the handler's return branch refill runs before the top-of-loop check. `0x03007FF4` is recommended: it is in the BIOS-reserved IWRAM tail, unused by the sound-buffer pointer (`0x03007FF0`), the flag word (`0x03007FF8`), and the handler pointer (`0x03007FFC`); `sentinel - 4` is `0x03007FF0`, also readable. The handler-pointer policy is the strict project policy: clear bit 0 (force ARM), require bit 1 clear (word-aligned), and require the 8-byte refill span to be in EWRAM, IWRAM, or ROM; every other class takes a distinct named stop.

**Primary recommendation:** Add `GBL_CPU_UNIT_HLE_IRQ` and `GBL_CPU_UNIT_HLE_IRQ_RETURN` as asynchronous units planned at the boundary sampler / top-of-loop, use the existing data-slot and fetch paths for all memory and time effects, add a single `irq_trampoline_active` state bit, and keep every new branch gated on `GBL_HLE_SERVICE_IRQ` so mask 0 is unchanged.

### Current code map (read this session)

| Concern | Location | What it does today |
|---------|----------|--------------------|
| IRQ eligibility + acceptance | `src/cpu.c:5414-5439` | Samples `IF & IE`, `IME`, `CPSR.I`; records `boundary_irq` and `next_instruction_address`. |
| IRQ exception scheduling | `src/cpu.c:5440-5452` | Schedules `GBL_EXCEPTION_IRQ`, sets `unit.asynchronous`, `instruction_address`, `thumb_state`. |
| Exception planning (IRQ) | `src/cpu.c:668-676` | Sets mode IRQ, vector 24, `stop_reason = GBL_CPU_STOP_IRQ_NO_BIOS`, `return_address = next + 4`. |
| Exception entry | `src/cpu.c:756-821` | Charges 1 internal cycle, writes `SPSR_irq`, sets `CPSR = IRQ|I|T0`, writes `LR_irq`, sets vector, sets `stopped = true` and the stop reason. |
| `GBL_CPU_STOP_IRQ_NO_BIOS` enum | `include/gamebloke/gamebloke.h:608` | Value `9`; maps to runner name `no-bios-irq` at `runner/run.c:1977`. |
| HLE service mask lookup | `src/cpu.c:2537-2549` | Skips `irq` rows because they carry `GBL_HLE_NO_SWI`; used only for SWI dispatch. |
| HLE planner tag lookup | `src/cpu.c:2553-2565` | Returns the planner tag for a registered SWI; `irq` is not reachable here. |
| SWI dispatch switch | `src/cpu.c:2657-2695` | Mask 0 -> exception; `cpuset` -> CpuSet planner; `none` -> named not-implemented stop. |
| HLE registry rows | `src/hle_services.h:17-23` | `irq` row: `X(irq, irq, GBL_HLE_NO_SWI, GBL_HLE_SERVICE_IRQ, none)`. |
| IRQ mask bit | `include/gamebloke/gamebloke.h:631` | `#define GBL_HLE_SERVICE_IRQ UINT32_C(1u << 5)`. |
| IRQ observation struct | `include/gamebloke/gamebloke.h:704-721` | `sampled`, `accepted`, `entered`, `entry_cycle`, `entry_internal_cycles`, `next_instruction_address`. |
| CPU state | `include/gamebloke/gamebloke.h:732-751` | `irq_r13_14[2]`, `spsr[5]`, `cpsr`, `irq_observation`; no active flag today. |
| Boot state | `src/machine.c:5968-5991` | Sets `SP_irq=0x03007FA0`, `SP_svc`, `SP_usr`, clears `0x03007FF8`/`0x03007FFC`. |
| Runner boot-state apply | `runner/run.c:2482-2493` | Applies the boot state when `hle_mask != 0`. |
| Unit advance / retire | `src/cpu.c:5779-5805` | Branch path sets `execution_address` and increments `retired_instructions`; non-branch path advances sequentially. Async units must not reach the retire increments. |
| Observation publish | `src/cpu.c:5818-5820` | Copies `boundary_irq` into `machine->cpu.irq_observation` after the unit. |

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| IRQ eligibility and acceptance sampling | CPU core (`src/cpu.c` boundary sampler) | Machine (`IF`/`IE`/`IME`) | The existing sampler already owns the predicate and the interrupted address. |
| IRQ mode entry / SPSR / CPSR / banked LR-SP | CPU core | — | Register banking is internal CPU state. |
| Frame push/pop | CPU core (data slots) | Bus (`gbl_bus_write`/`gbl_bus_read`) | Guest-visible memory effects must use the normal bus path and time authority. |
| Handler-pointer read and validation | CPU core | Bus region map (`gbl_bus_region_for_address`) | The pointer word is IWRAM; the policy is CPU/evidence policy. |
| Guest handler execution | CPU core (normal decode/execute) | — | The handler is ordinary guest code. |
| Sentinel return interception | CPU core (top-of-loop) | — | Machine action, not a guest instruction. |
| Entry/return time accounting | Bus/time authority (`gbl_bus_internal`, data slots) | CPU core | Keeps `time.cycles` equal to the component sum. |
| Boot state (`SP_irq`) | Machine (`gbl_machine_apply_hle_boot_state`) | Runner/adapter | Phase 50 owns it; this phase consumes it. |
| Stop naming and result mapping | CPU core + runner (`runner/run.c`) | — | New named terminal stops must be observable. |
| Tests | `tests/cpu_test.c`, `tests/core.cmake`, `tests/inventory/ci.txt` | `contracts/hle-evidence.json` | Matches the existing HLE test pattern. |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| C17 | existing | Emulator core | Project baseline; no new runtime dependency. |
| CMake / Ninja | 3.25+ / existing | Build, CTest, gates | Canonical lane `cmake --workflow --preset ci`. |
| Python 3.8+ stdlib | existing | Gate scripts (`unittest`) | Existing HLE parity/evidence gates. |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| No new package | — | — | This phase adds no dependency. |

**Installation:**
```bash
# No install step. The phase extends the existing core and tests only.
```

**Version verification:** No package versions to verify. The host toolchain was checked this session: `cmake 4.4.3`, `ninja 1.13.2`, `Apple clang 21.0.0`, `Python 3.15.2`; `build/ci/cpu_test` already exists.

## Package Legitimacy Audit

> Not applicable. This phase installs no external package. No registry lookup is required.

## Architecture Patterns

### System Architecture Diagram

```text
instruction boundary (pipeline[0] and pipeline[1] valid)
        |
        v
[top-of-loop sentinel check]  <-- irq_trampoline_active && execution_address == sentinel | sentinel-4
        |                                   |
        | (not a sentinel)                  | (sentinel)
        v                                   v
[boundary IRQ sampler]                 [GBL_CPU_UNIT_HLE_IRQ_RETURN]
  IF & IE & IME & !CPSR.I                  6 word reads from IRQ SP
        |                                  register effects r0-r3,r12,lr,sp
        | accepted && IRQ mask bit         CPSR <- SPSR_irq
        v                                  PC <- popped LR - 4, clear pipeline
[GBL_CPU_UNIT_HLE_IRQ plan]                active <- false
  read [0x03007FFC], validate
  frame writes SP-24..SP-4
  refill at handler
  internal entry cost
        |
        v
[execute: generic internal + data slots]
  spsr_irq <- CPSR; CPSR <- IRQ|I|T0
  LR_irq <- sentinel; SP_irq <- SP-24
  active <- true
        |
        v
[refill at handler; execution_address <- handler; no retire]
        |
        v
[guest handler runs: ordinary decode/execute]
        |
        v
  BX LR / POP {pc} / LDMFD {...,pc}  --> execution_address = sentinel
  SUBS PC, LR, #4                    --> execution_address = sentinel - 4
        |
        v
  (back to top-of-loop sentinel check)
```

### Recommended Project Structure

```text
src/
├── cpu.c                 # new unit kinds, plan/execute, sentinel check, stop reasons
├── hle_services.h        # irq planner tag: none -> irq
├── machine.c             # boot state already supplies SP_irq (Phase 50)
include/gamebloke/
└── gamebloke.h           # irq_trampoline_active field; new stop reason enum values
tests/
├── cpu_test.c            # new hle.irq / irq.trampoline selector and matrix
├── fixtures/
│   └── instruction_image.c  # owned synthetic IRQ ROM only if a runner-level test is added
├── core.cmake            # register the new selector
├── inventory/ci.txt      # register the CI row
├── state_check.h         # extend gbl_test_cpu_equal / direct-start helper
└── gates/
    ├── test_hle_parity.py     # planner tag expectation + negative control
    └── hle_evidence.py        # manifest/inventory reconciliation
contracts/
├── hle-services.json     # irq.return text
└── hle-evidence.json     # add new HLE-ish check IDs
docs/
└── profile-agb-hle.md    # prose: irq implemented
```

### Pattern 1: Asynchronous HLE unit planned at the boundary sampler

**What:** The unit is built before decode (like the existing asynchronous `GBL_EXCEPTION_IRQ`), then flows through the normal time-operation, preflight, data-slot, fetch, and advance path.

**When to use:** Any machine action that has memory/time effects but retires no guest instruction.

**Example (existing pattern):**
```c
/* Source: src/cpu.c:5440-5451 */
if (boundary_irq.accepted) {
    if (!gbl_cpu_schedule_exception(&unit, GBL_EXCEPTION_IRQ)) {
        run_result.termination = GBL_RUN_STOPPED;
        run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        break;
    }
    unit.asynchronous = true;
    unit.instruction_address = boundary_irq.next_instruction_address;
    unit.thumb_state = (machine->cpu.cpsr & GBL_CPU_CPSR_T) != 0u;
    asynchronous_irq = true;
}
```

**HLE branch:** wrap this block in `if ((machine->hle_service_mask & GBL_HLE_SERVICE_IRQ) != 0u)` and substitute the new planner; keep the original `else` path byte-identical.

### Pattern 2: Effects at plan time, commit at execute time

**What:** All addresses, values, guard decisions, and cycle costs are decided in the planner before any memory effect. Data slots are executed by the generic loop; register/status effects are committed by `gbl_cpu_commit_effects`.

**When to use:** Every new unit, so a preflight refusal writes nothing.

**Example (existing pattern):**
```c
/* Source: src/cpu.c:410-428 */
static bool gbl_cpu_add_data_write_slot(gbl_cpu_unit *unit, uint32_t address,
                                        uint8_t width, uint32_t value)
{
    ...
    slot = &unit->data_slots[unit->data_slot_count];
    *slot = (gbl_cpu_data_slot){
        .operation = GBL_CPU_DATA_WRITE,
        .access_class = GBL_BUS_CLASS_NONSEQUENTIAL,
        .address = address,
        .write_value = value,
        .width = width,
        .result_index = UINT8_MAX
    };
    unit->data_slot_count++;
    return true;
}
```

### Pattern 3: One status effect per unit (capacity is 1)

**What:** `GBL_CPU_STATUS_EFFECT_MAX` is `1u`; a unit can commit only one CPSR/SPSR status effect. The IRQ entry needs both `SPSR_irq <- CPSR` and `CPSR <- IRQ|I`, so perform the mode switch imperatively in a dedicated execute step instead of two status effects.

**Example (verbatim constraint):**
```c
/* Source: src/cpu.c:52 */
#define GBL_CPU_STATUS_EFFECT_MAX 1u
```

### Anti-Patterns to Avoid

- **Reusing `GBL_CPU_UNIT_EXCEPTION`:** it sets `cpu->stopped = true` and `stop_reason = GBL_CPU_STOP_IRQ_NO_BIOS` (`src/cpu.c:818-819`). Add dedicated kinds; do not add flags that make the exception path stop or not stop conditionally.
- **Computing the resume address from the sentinel:** the sentinel is only a trap address. The real resume address is the pushed `next + 4`; the epilogue must use the popped LR.
- **Putting the sentinel outside the bus map:** the return branch refill faults before the top-of-loop check. Use readable IWRAM.
- **Writing `0x03007FF8`, acking `IF`, or setting `IME`/`IE` in the trampoline:** the guest handler owns all three.
- **Skipping the frame push when `SP_irq` is zero:** the contract requires the push and a named stack stop instead.
- **Treating bit 0 of the handler pointer as Thumb:** force ARM; ignore bit 0; require bit 1 clear.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Time accounting for entry/frame/return | A separate cycle counter | Existing `gbl_cpu_build_time_operations` + `gbl_cpu_preflight` + `gbl_bus_internal` | The evidence validator requires `time.cycles` to equal the component sum. |
| Bus memory effects | Direct `iwram[]` writes for the frame | `gbl_cpu_add_data_write_slot` / `gbl_cpu_add_data_read_slot` | Guest-visible, traced, time-charged, and preflight-safe. |
| Region classification | A new address classifier | `gbl_bus_region_for_address` (`include/gamebloke/gamebloke.h:521`) | One authority for the bus map. |
| Register banking | Manual `irq_r13_14[]` indexing for every access | `gbl_cpu_read_register_in_bank` / `gbl_cpu_write_register_in_bank` where a bank is needed; direct bank reads only where the epilogue must be mode-independent | Keeps the bank rules in one place. |
| Sentinel detection | Decoding the sentinel instruction | Top-of-loop `execution_address` comparison | The sentinel word is not a real instruction. |
| Nested IRQ stack | A bounded trampoline stack | Named terminal stop (`hle-irq-nested`) | Deferred by CONTEXT.md. |

**Key insight:** The existing unit pipeline already provides preflight, time, trace, and effect ordering. The trampoline is a new *plan* over that pipeline, not a new execution engine.

## Common Pitfalls

### Pitfall 1: The trampoline acknowledges `IF` or writes `0x03007FF8`
**What goes wrong:** The handler sees cleared `IF`, does no per-frame work, and the evidence proves the shortcut rather than the contract.
**Why it happens:** It makes `VBlankIntrWait` "just work".
**How to avoid:** Entry touches only SPSR/CPSR, IRQ-bank LR/SP, and the pushed frame. Test with a no-op handler: after return, `IF` and `0x03007FF8` must be unchanged and `IME`/`IE` must be unchanged.
**Warning signs:** A write to `0x04000202` or `0x03007FF8` in the entry path; `IntrWait` passing with a handler that only returns.
**Source:** `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md:73-99]`

### Pitfall 2: The sentinel return loses the interrupted address or faults on refill
**What goes wrong:** The epilogue resumes at the sentinel, or the refill at the sentinel faults.
**Why it happens:** `LR_irq` is overwritten with the sentinel and later used as the resume address; or the sentinel is outside the bus map.
**How to avoid:** Push `next + 4` into the frame, set `LR_irq = sentinel`, and in the epilogue set `PC = popped LR - 4`. Put the sentinel in readable IWRAM. Accept `sentinel` and `sentinel - 4`.
**Warning signs:** `PC` derived from the sentinel; only `BX LR` tested; a bus error at the first return.
**Source:** `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md:170-199]`

### Pitfall 3: The handler pointer is zero, BIOS, I/O, unaligned, or treated as Thumb
**What goes wrong:** A zero/unmapped pointer executes open-bus garbage or jumps into the BIOS region; a Thumb bit switches ISA.
**Why it happens:** The pointer is loaded and jumped to without validation; bit 0 is honored.
**How to avoid:** Validate at plan time: zero -> named stop; clear bit 0 (ARM); bit 1 set -> unaligned stop; region must be EWRAM/IWRAM/ROM; validate the 8-byte refill span. Never jump to `0x0`.
**Warning signs:** A fetch bus error instead of a named stop; a Thumb pointer executes ARM garbage.
**Source:** `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md:202-228]`

### Pitfall 4: Trace and instruction counts change silently
**What goes wrong:** The async entry/return retires an instruction or emits an instruction trace record, breaking determinism and mask-0 comparisons.
**Why it happens:** A new unit kind is not marked `asynchronous`, or the epilogue is treated as an instruction.
**How to avoid:** Mark both new kinds `asynchronous`; never increment `retired_instructions` in their advance paths; assert the count around the IRQ; add a mask-0 byte-identical control.
**Warning signs:** The instruction count jumps at each IRQ; the trace loses the exception record; a mask-0 run differs from the pre-change run.
**Source:** `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md:539-551]`

### Pitfall 5: Nested/re-entrant IRQs corrupt the trampoline state
**What goes wrong:** A second entry overwrites `SPSR_irq`/`LR_irq` and the sentinel state; the epilogue returns to the wrong place.
**Why it happens:** A handler clears `CPSR.I` and a second source fires while active.
**How to avoid:** Refuse a second entry with a named terminal stop (`hle-irq-nested`). Test a handler that clears `CPSR.I` with a pending source.
**Warning signs:** A handler that re-enables IRQs causes a wrong return or bus error.
**Source:** `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md:554-565]`

### Pitfall 6: Time accounting drifts
**What goes wrong:** `time.cycles` differs from the component sum, or the entry cost is charged twice/zero times.
**Why it happens:** The entry cost is charged both in `unit.internal_cycles` and in a manual `gbl_bus_internal` call; or the frame writes are not included in the preflight.
**How to avoid:** Set `unit.internal_cycles` for the entry cost and let the generic charge at `src/cpu.c:5636-5648` run once; schedule the frame writes as data slots so the time builder includes them; use the existing `run_result_components_match` helper in tests.
**Warning signs:** `bad-time-components`; `entry_internal_cycles` zero while a cost was charged.
**Source:** `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md:524-535]`

### Pitfall 7: Mask-0 behavior changes
**What goes wrong:** The no-BIOS IRQ stop's cycles, instructions, trace, or result fields change.
**Why it happens:** A new branch is not gated on the IRQ mask bit, or the sentinel check is not gated on the active flag.
**How to avoid:** Gate the boundary-sampler HLE branch on `GBL_HLE_SERVICE_IRQ`; gate the sentinel check on `irq_trampoline_active`; add a mask-0 IRQ control asserting the exact `no-bios-irq` stop.
**Warning signs:** A mask-0 run differs from the v14/reference run.
**Source:** `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md:544-551]`

## Code Examples

### Existing acceptance predicate and interrupted address
```c
/* Source: src/cpu.c:5429-5451 (read this session) */
boundary_irq.eligible_sources = (uint16_t)(
    boundary_irq.interrupt_flags & boundary_irq.interrupt_enable);
boundary_irq.eligible = boundary_irq.eligible_sources != 0u;
boundary_irq.master_enabled = boundary_irq.interrupt_master_enable != 0u;
boundary_irq.cpu_masked = (machine->cpu.cpsr & GBL_CPU_CPSR_I) != 0u;
boundary_irq.accepted = boundary_irq.eligible &&
                        boundary_irq.master_enabled &&
                        !boundary_irq.cpu_masked;
if (boundary_irq.accepted) {
    if (!gbl_cpu_schedule_exception(&unit, GBL_EXCEPTION_IRQ)) { ... }
    unit.asynchronous = true;
    unit.instruction_address = boundary_irq.next_instruction_address;
    unit.thumb_state = (machine->cpu.cpsr & GBL_CPU_CPSR_T) != 0u;
    asynchronous_irq = true;
}
```

### Existing exception entry (what the HLE path must reproduce, minus the stop)
```c
/* Source: src/cpu.c:797-820 (read this session) */
cpu->spsr[plan.spsr_index] = plan.reset_policy ? 0u : saved_cpsr;
next_cpsr = saved_cpsr & ~(GBL_CPU_CPSR_T | GBL_CPU_CPSR_MODE_MASK);
next_cpsr |= plan.mode | GBL_CPU_CPSR_I;
if (kind == GBL_EXCEPTION_RESET || kind == GBL_EXCEPTION_FIQ) {
    next_cpsr |= GBL_CPU_CPSR_F;
}
cpu->cpsr = next_cpsr;
gbl_cpu_write_register(cpu, (uint8_t)14u, plan.link_register);
cpu->execution_address = plan.vector;
cpu->pipeline[0] = (gbl_cpu_pipeline_entry){ 0 };
cpu->pipeline[1] = (gbl_cpu_pipeline_entry){ 0 };
cpu->next_fetch_sequential = false;
...
cpu->stopped = true;
cpu->stop_reason = plan.stop_reason;
```
**HLE difference:** do not set `execution_address = 24`, do not clear the pipeline to the vector, and do not set `stopped`. Instead set `execution_address = handler`, refill at the handler, and keep running.

### Existing IRQ return-address computation
```c
/* Source: src/cpu.c:668-676 (read this session) */
case GBL_EXCEPTION_IRQ:
    destination_mode = GBL_CPU_MODE_IRQ;
    vector = 24u;
    stop_reason = GBL_CPU_STOP_IRQ_NO_BIOS;
    if (!gbl_cpu_address_add(context->next_address, UINT32_C(4),
                             &return_address)) {
        return false;
    }
    break;
```
**Use:** the pushed frame's LR value is `next_instruction_address + 4`; the epilogue's `PC = popped_lr - 4`.

### Recommended entry planner shape (project-selected)
```c
/* Recommended; not existing code. All values computed at plan time. */
const uint32_t handler_word = gbl_cpu_hle_read_handler_pointer(machine); /* 0x03007FFC */
const uint32_t handler = gbl_cpu_hle_validate_handler(machine, handler_word,
                                                      &stop_reason);
const uint32_t sp_irq = machine->cpu.irq_r13_14[0];
const uint32_t frame_base = sp_irq - 24u;
const uint32_t return_address = boundary_irq.next_instruction_address + 4u;

/* 6 frame writes: [base+0]=r0, +4=r1, +8=r2, +12=r3, +16=r12, +20=lr */
gbl_cpu_add_data_write_slot(&unit, frame_base +  0u, 4u, machine->cpu.r0_7[0]);
/* ... r1..r3, r12 = machine->cpu.usr_r8_14[4] ... */
gbl_cpu_add_data_write_slot(&unit, frame_base + 20u, 4u, return_address);

unit.kind = GBL_CPU_UNIT_HLE_IRQ;
unit.asynchronous = true;
unit.internal_cycles = 1u;              /* project-selected entry cost, charged once */
unit.fetch_count = 2u;
unit.fetch_width = 4u;
unit.fetch_address[0] = handler;
unit.fetch_address[1] = handler + 4u;
unit.fetch_class[0] = GBL_BUS_CLASS_NONSEQUENTIAL;
unit.fetch_class[1] = GBL_BUS_CLASS_SEQUENTIAL;
```

### Recommended epilogue planner shape (project-selected)
```c
/* Recommended; not existing code. current IRQ SP is the frame base after the push.
 * Actual helper signature (src/cpu.c:358-389):
 *   gbl_cpu_add_data_read_slot(unit, address, width, alignment_lane,
 *                              rotate_word_read, &result_index)
 * It assigns result indices 0..5 in call order and increments result_count. */
const uint32_t sp = machine->cpu.irq_r13_14[0];
for (i = 0u; i < 6u; ++i) {
    uint8_t result_index;
    gbl_cpu_add_data_read_slot(&unit, sp + i * 4u, 4u, 0u, false,
                               &result_index);
}
unit.kind = GBL_CPU_UNIT_HLE_IRQ_RETURN;
unit.asynchronous = true;
/* result_count is already 6 (incremented by the six read slots). */
/* r0-r3,r12 from results 0-4; LR_irq from result 5; SP_irq = sp + 24 */
gbl_cpu_add_result_register_effect(&unit,  0u, 0u, 0u);
gbl_cpu_add_result_register_effect(&unit,  1u, 0u, 1u);
gbl_cpu_add_result_register_effect(&unit,  2u, 0u, 2u);
gbl_cpu_add_result_register_effect(&unit,  3u, 0u, 3u);
gbl_cpu_add_result_register_effect(&unit, 12u, 0u, 4u);
gbl_cpu_add_result_register_effect(&unit, 14u, GBL_CPU_MODE_IRQ, 5u);
gbl_cpu_add_literal_register_effect(&unit, 13u, GBL_CPU_MODE_IRQ, sp + 24u);
/* Exactly one status effect: CPSR <- SPSR_irq */
gbl_cpu_add_status_effect(&unit, UINT32_MAX, machine->cpu.spsr[1]);
/* Advance: execution_address = unit.results[5] - 4u; clear pipeline; active = false. */
```

### Existing stop-reason mapping (must be extended)
```c
/* Source: runner/run.c:1977-1989 (read this session) */
case GBL_CPU_STOP_IRQ_NO_BIOS: name = "no-bios-irq"; break;
...
case GBL_CPU_STOP_HLE_CPUSET_GUARD:
    name = "hle-cpuset-guard";
    break;
case GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED:
    name = "hle-service-not-implemented";
    break;
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Terminal `no-bios-irq` stop after exception entry | Asynchronous HLE trampoline with a sentinel return, only when the IRQ mask bit is set | Phase 51 (this phase) | The route can pass the first IRQ; mask 0 unchanged. |
| One planner for all HLE SWIs | Per-service planner tags (`cpuset`, `none`, now `irq`) | Phase 50 (registry) / Phase 51 (`irq`) | The `irq` row stops being `none`; the parity gate must be updated. |
| Project-selected boot state applied by the runner | Same boot state consumed by the trampoline | Phase 50 | `SP_irq = 0x03007FA0` is available before the first push; a zero stack is a named stop. |

**Deprecated/outdated:**
- The `contracts/hle-services.json` `irq.return` text "registered in Phase 50 but not implemented" must be replaced with the implemented behavior and evidence ceiling.

## Assumptions Log

> Claims tagged `[ASSUMED]` or "Recommended" below are design choices, not verified existing behavior.

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Sentinel `0x03007FF4` is unused and readable; `sentinel - 4 = 0x03007FF0` is the sound-buffer pointer word and is readable. | Summary / Code Examples | A guest that uses `0x03007FF4` would collide; a non-readable sentinel would fault the return refill. The address is Claude's discretion and must be recorded in the phase record. |
| A2 | Validating the 8-byte refill span (handler and handler+4) against EWRAM/IWRAM/ROM is sufficient; a ROM pointer beyond the loaded image should be treated as not fetchable. | Common Pitfalls 3 | A handler at the ROM tail could execute open-bus bytes; the planner may need an explicit ROM-extent check. |
| A3 | The entry internal cost is 1 cycle (matching `exception_entry_cycles: 1` in the profile) and is charged once via `unit.internal_cycles`. | Code Examples / Validation | If the project selects a different cost, the determinism/characterization numbers change; the contract only says "project-selected". |
| A4 | The epilogue charges only the six bus reads, with no extra internal cost. | Code Examples | A different return cost would change cycle counts; not gated by the requirements. |
| A5 | The `phase8.irq.sample.entered` observation can be recorded for an HLE IRQ without setting `last_exception = irq` (or the validator must be extended). | Open Questions | If `last_exception = irq` is set, `cmake/CheckResult.cmake:2379-2383` demands a `no-bios-irq` stop and the result is rejected. |
| A6 | The handler pointer word is read directly from IWRAM at plan time rather than as a timed bus read; the entry cost covers it. | Summary | A timed pointer read would add a cycle and change the observation; the contract only requires the pointer be read. |

## Open Questions (RESOLVED)

1. **Runner-level HLE IRQ observation vs. unit-level tests**
   - What we know: HLE-17 requires unit tests and a mask-0 control; the existing `phase8` validator rejects an `entered` IRQ that does not stop with `no-bios-irq` when `last_exception == irq` (`cmake/CheckResult.cmake:2379-2383`).
   - What's unclear: whether Phase 51 should add a runner-level synthetic IRQ ROM and a new additive `hle.irq` observation, or keep the phase unit-level and defer runner integration to Phase 53/54.
   - Recommendation: keep Phase 51 unit-level (satisfies HLE-14..17); if a runner result is added, do not set `last_exception = irq` for the HLE path or extend the validator with an additive model. Record the decision.
   - **Resolved:** Phase 51 stays unit-level (plans 01-03); no runner synthetic IRQ ROM is added, and the HLE entry path does not set `last_exception`. Runner integration is deferred to Phases 53/54.

2. **ROM-extent validation for the handler pointer**
   - What we know: `gbl_bus_region_for_address` classifies `0x08000000-0x0DFFFFFF` as ROM; a fetch beyond `machine->rom_length` returns `GBL_BUS_OUTCOME_ROM_TAIL` with status OK and open-bus bytes.
   - What's unclear: whether a handler pointer in ROM but beyond the loaded image is "unmapped" for the guard.
   - Recommendation: treat a ROM handler whose 8-byte refill span exceeds `machine->rom_length` as `hle-irq-handler-unmapped` (or a distinct not-fetchable stop), so the trampoline never executes open-bus bytes.
   - **Resolved:** Plan 02 treats a ROM handler whose handler-plus-8 span exceeds `0x08000000 + machine->rom_length` as `GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED`; no separate ROM-tail stop reason is added.

3. **Nested policy: stop vs. bounded stack**
   - What we know: CONTEXT.md locks "refuse a second entry with a named terminal stop".
   - What's unclear: none for this phase; the bounded stack is deferred.
   - Recommendation: implement the named stop; test a handler that clears `CPSR.I` with a pending source.
   - **Resolved:** Plan 02 checks `irq_trampoline_active` first and stops with `GBL_CPU_STOP_HLE_IRQ_NESTED` before reading the pointer or touching the stack; the bounded stack stays deferred.

4. **`contracts/hle-services.json` and `docs/profile-agb-hle.md` update scope**
   - What we know: the `irq` row exists but says "not implemented"; the parity gate expects the `irq` planner tag `none` (`tests/gates/test_hle_parity.py:209-210`).
   - What's unclear: whether the profile narrative's "remaining names are registered" prose must change.
   - Recommendation: update the `irq.return` text, the planner tag to `irq`, the parity gate's expected planner + a wrong-tag negative control, and the narrative prose together.
   - **Resolved:** Plan 04 updates the `irq.return` contract text, changes the planner tag to `irq`, adds the explicit parity mapping and `test_irq_planner_tag_fails`, and updates the profile narrative to name the implemented trampoline and its must-nots.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CMake | Build/gates | ✓ | 4.4.3 | — |
| Ninja | Build | ✓ | 1.13.2 | — |
| C compiler | Core/tests | ✓ | Apple clang 21.0.0 | — |
| Python 3.8+ | HLE gates | ✓ | 3.15.2 | — |
| Existing `build/ci` | Quick test runs | ✓ | — | Reconfigure with `cmake --workflow --preset ci` |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** none.

## Validation Architecture

> `workflow.nyquist_validation` is `true` in `.planning/config.json`; this section is required.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | CTest (CMake 3.25+) with C test binaries and Python 3 `unittest` gates |
| Config file | `CMakePresets.json` (preset `ci`), `tests/core.cmake`, `tests/gates.cmake` |
| Quick run command | `build/ci/cpu_test hle.irq` (new selector; exact name is the planner's choice) |
| Full suite command | `cmake --workflow --preset ci` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| HLE-14 | Accepted IRQ enters IRQ mode, pushes the 24-byte frame, loads the handler, returns via the sentinel; mask-0 stop unchanged | unit | `build/ci/cpu_test hle.irq` | ❌ Wave 0 (add group) |
| HLE-15 | No `IF` ack, no `0x03007FF8` write, no `IME`/`IE` change, no default handler | unit | `build/ci/cpu_test hle.irq` | ❌ Wave 0 |
| HLE-16 | Zero/BIOS/I-O/unaligned/unmapped pointer stops; four return forms; nested stop | unit | `build/ci/cpu_test hle.irq` | ❌ Wave 0 |
| HLE-17 | Trampoline matrix + mask-0 control; trace/instruction counts stable | unit + gate | `build/ci/cpu_test hle.irq` and `ctest --test-dir build/ci -R 'hle\\.(parity|evidence)'` | ❌ Wave 0 (selector + inventory + manifest) |

### Sampling Rate
- **Per task commit:** `build/ci/cpu_test hle.irq` (and the existing `build/ci/cpu_test irq.boundary` for the no-BIOS control).
- **Per wave merge:** `cmake --workflow --preset ci`.
- **Phase gate:** Full suite green before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `tests/cpu_test.c` — new `CPU_TEST_GROUP("hle.irq", N, ...)` with the trampoline matrix, pointer classes, return forms, nested policy, and mask-0 control.
- [ ] `tests/core.cmake` — add the new selector to the `foreach(selector IN ITEMS ...)` list (around line 434-440).
- [ ] `tests/inventory/ci.txt` — add the new CI row (e.g. `cpu.hle.irq core,cpu,unit`).
- [ ] `contracts/hle-evidence.json` — add the new HLE-ish check ID to `checks` (the evidence gate reconciles both directions).
- [ ] `tests/state_check.h` — extend `gbl_test_cpu_equal` and `gbl_test_cpu_is_direct_start` for the new `irq_trampoline_active` field.
- [ ] `tests/runner_test.c` — add the new stop reasons to the stop-reason table (if new enum values are added).
- [ ] `tests/gates/test_hle_parity.py` — expect the `irq` planner tag and add a wrong-tag negative control.
- [ ] `tests/fixtures/instruction_image.c` + `CMakeLists.txt` — only if a runner-level synthetic IRQ ROM is added.

*(If the phase stays unit-only, no new fixture artifact is required; the evidence manifest still needs the new check ID.)*

## Security Domain

> `security_enforcement` is enabled (ASVS level 1); this section is required.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | — |
| V3 Session Management | no | — |
| V4 Access Control | no | — |
| V5 Input Validation | yes | Validate the guest-controlled handler pointer (alignment, region, extent) and the `SP_irq` frame span before any effect; bound execution with the existing cycle budget. |
| V6 Cryptography | no | — |

### Known Threat Patterns for this stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Out-of-bounds write via a bad `SP_irq` | Tampering | Validate the 24-byte frame span is in EWRAM/IWRAM before scheduling any write; named `hle-irq-stack-invalid` stop, no write. |
| Arbitrary fetch/execute via `0x03007FFC` | Elevation of privilege / Tampering | Validate alignment, force ARM, require EWRAM/IWRAM/ROM, validate the 8-byte refill span; distinct named stops; never jump to `0x0`. |
| Open-bus execution at the ROM tail | Information disclosure / Tampering | Validate the ROM extent (Open Question 2) or treat a tail pointer as unmapped. |
| Nested IRQ state corruption | Tampering | Refuse a second entry with a named stop while `irq_trampoline_active`. |
| Host memory exposure | Information disclosure | All reads/writes are guest memory through the bus; no host pointer is exposed. |
| Rights-bearing content in CI | — | Owned synthetic fixtures only; no BIOS bytes, no commercial ROM/save. |

## Sources

### Primary (HIGH confidence)
- Repository code read directly this session:
  - `src/cpu.c`: unit kinds `84-97`; `gbl_hle_plan` `142-148`; `gbl_cpu_unit` `151-191`; status-effect cap `52`; exception prepare `595-710` (IRQ `668-676`); enter exception `756-821` (mode set `797-820`); banked register read/write `998-1088`; commit effects `1090-1115`; refill `835-854`; PC write `1577-1603`; schedule exception `1749-1756`; HLE planner/registry `2525-2695`; decode `3326-3525`; preflight `3527-3798`; fetch unit `3800-3865`; stop mapping `4276-4315`; time builder `4363-4542`; HLE SWI execute `5046-5127`; run loop `5129-5831` (boundary sampler `5414-5453`; exception block `5558-5635`; internal charge `5636-5648`; data slots `5665-5723`; fetch `5771-5777`; advance `5779-5805`; observation `5818-5820`).
  - `src/machine.c`: reset `5772-5860`; `gbl_machine_set_hle_services` `5957-5966`; `gbl_machine_apply_hle_boot_state` `5968-5991`.
  - `src/hle_services.h:17-23` (six-row registry; `irq` planner `none`).
  - `include/gamebloke/gamebloke.h`: stop reasons `598-619`; mask bits `621-635`; boot constants `640-648`; IRQ observation `701-721`; CPU state `730-751`; machine struct `872-917`; `gbl_bus_region_for_address` declaration `521`.
  - `src/bus.c`: region map `77-105`; read lane `578-717`; write lane `811-913`; read role `916-980`.
  - `runner/run.c`: provider/mask/boot state `2435-2494`; stop names `1966-2006`.
  - `runner/result.c`: phase8 serialization `1246-1332`.
  - `cmake/CheckResult.cmake`: phase8 IRQ validation `2300-2386`.
  - `tests/cpu_test.c`: IRQ boundary tests `14688-14765`; HLE tests `18067-18940`; selector registry `19397-19515`.
  - `tests/state_check.h`: CPU equality `449-521`; direct-start `523-554`.
  - `tests/gates/test_hle_parity.py`: planner expectations `59-70`, `191-214`, negative controls `420-450`.
  - `tests/gates/test_hle_evidence.py`: manifest/inventory reconciliation.
  - `tests/gates/hle_runner.cmake`, `tests/core.cmake:410-444`, `tests/inventory/ci.txt`.
  - `contracts/hle-services.json` (`irq` row), `contracts/hle-evidence.json`, `profiles/agb-hle.json` (`bios_boot_state`, `irq_input_power_policy`).
- `.planning/research/v15.0-first-visible-session/SUMMARY.md` — "Recommended trampoline contract" (authoritative design).
- `.planning/research/v15.0-first-visible-session/FEATURES.md` — service semantics and IWRAM map.
- `.planning/research/v15.0-first-visible-session/PITFALLS.md` — CP-2/CP-4/CP-5/CP-6/MP-7/MP-8/MP-9.
- `.planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-CONTEXT.md` — locked decisions.

### Secondary (MEDIUM confidence)
- GBATEK, GBA Interrupt Control and BIOS RAM Usage: <https://problemkaputt.de/gbatek-gba-interrupt-control.htm>, <https://problemkaputt.de/gbatek-bios-ram-usage.htm>.
- GBA BIOS Reference, IRQ Dispatcher/Boot/IWRAM: <https://retrointernals.github.io/gba-bios-reference/10_irq_boot_and_iwram/>.
- ARM7TDMI Technical Reference Manual DDI 0210C — exception entry/return.

### Tertiary (LOW confidence)
- mGBA / VBA-M / emibios HLE dispatchers — comparison only; no code copied.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependency; host toolchain checked.
- Architecture: HIGH for the existing code paths; MEDIUM for the project-selected trampoline plan (sentinel address, entry cost, epilogue cost).
- Pitfalls: HIGH — grounded in read code paths and the project's own research.

**Research date:** 2026-12-10
**Valid until:** 2026-12-24 (fast-moving phase; re-check if the registry/profile/evidence schema changes).
