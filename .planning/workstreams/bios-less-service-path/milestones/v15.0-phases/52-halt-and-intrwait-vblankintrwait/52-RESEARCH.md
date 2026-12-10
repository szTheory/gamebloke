# Phase 52: Halt and IntrWait/VBlankIntrWait - Research

**Researched:** 2026-12-10
**Domain:** GBA ARM7TDMI HLE wait services in a deterministic C17 emulator core
**Confidence:** HIGH for the existing code paths and test seams; MEDIUM for the
wait-service semantics (secondary-source-qualified, project-selected where the
sources conflict); LOW for any hardware-equivalence or Golden Sun claim.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Halt (SWI 0x02)
- Map `Halt` to the existing `GBL_MACHINE_POWER_HALTED` state; wake on
  `(IE & IF) != 0` independent of `IME` and `CPSR.I`; return immediately if an
  interrupt is already pending; do not clear `IF`. — **Reversibility:** costly — the
  wake contract is observed by the guest and later services.
- Do not model `HALTCNT` (`0x04000301`) as a guest-writable register in this phase.

#### IntrWait (SWI 0x04) and VBlankIntrWait (SWI 0x05)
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

#### Planner dispatch
- Replace the hardcoded CpuSet planner with per-service plan/executor dispatch;
  `cpuset` stays byte-identical. — **Reversibility:** costly — it changes the
  dispatch seam used by every service.

### Decided autonomously
- [Tests] Q: "How is the flag word seeded?" → Selected: "the synthetic handler increments a memory counter and ORs the serviced bit into 0x03007FF8" — cheap to undo: test-only.
- [Timeout] Q: "What bounds a hung wait?" → Selected: "the existing unit/cycle budget, surfaced as a named wait-timeout stop" — cheap to undo: internal policy.
- [VBlank] Q: "Separate service or wrapper?" → Selected: "VBlankIntrWait delegates to IntrWait(1,1)" — cheap to undo: internal code.

### Claude's Discretion
- Exact refusal-code names, the wait-completion helper name, and the test selector
  name, following existing conventions.

### Deferred Ideas (OUT OF SCOPE)
- `HALTCNT` as a guest-writable register; nested IRQ support; SVC/System-mode
  modeling.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-18 | `Halt` maps to the existing HALTED state, wakes on `(IE & IF) != 0` independent of `IME` and `CPSR.I`, returns immediately when an interrupt is already pending, and does not clear `IF`. | The existing `gbl_cpu_wait_halted` already implements the wake condition (`pending = IF & IE & 0x3FFF`, no `IME`/`CPSR.I` term). The Halt planner only has to set `power_state = HALTED` (or skip it when pending) and schedule the normal sequential fetch. |
| HLE-19 | `IntrWait` preserves the caller's `CPSR.I`, does not set `IE`, forces `IME=1`, waits on the 16-bit flag word at `0x03007FF8` while the guest handler runs, clears matched bits on return, and completes the `r0=0` immediate case; `VBlankIntrWait` is `IntrWait(1,1)`. | Add a persistent wait state to `gbl_cpu_state`, read/write the flag word through a small IWRAM helper, write `IME=1` through a normal data-slot so the time preview and machine agree, and add a completion check after the boundary sampler / sentinel epilogue and before decode. |
| HLE-20 | Per-service SWI planner dispatch replaces the hardcoded CpuSet planner; tests prove each service gets its own plan/executor and `cpuset` stays byte-identical. | The registry already carries a planner tag per service (`cpuset`/`irq`/`none`). Add `halt`/`intrwait`/`vblankintrwait` tags, a `planner` discriminator on `gbl_hle_plan`, a dispatch switch in `gbl_cpu_dispatch_swi`, and a dispatcher around the existing CpuSet executor. |
</phase_requirements>

## Summary

Phase 52 is a bounded extension of the decode-time HLE seam that Phase 51 already
established. The core already has every needed primitive: the `HALTED` power
state and its `(IF & IE) != 0` wake path, the boundary IRQ sampler, the IRQ
trampoline that runs the guest handler, and a per-service planner tag in the
closed registry. The work is to (1) give `halt`, `intrwait`, and
`vblankintrwait` their own planner tags and plan/executor functions, (2) add a
persistent `intrwait` wait state and a completion check around the existing wait
path, and (3) prove `cpuset` behavior is unchanged.

Two constraints drive the design. First, `IME` is part of the canonical time
state compared by `gbl_cpu_time_preview_matches_machine`, so `IntrWait` cannot
force `IME=1` by assigning `machine->interrupt_master_enable` in the executor;
it must schedule a normal 16-bit data-slot write to `0x04000208`. Second, the
completion check must run **after** the boundary sampler and **before** decode,
and must be gated off while the IRQ handler is active
(`irq_trampoline_active`) and while an asynchronous IRQ unit is planned; running
it earlier would re-halt before the handler can run, and running it during the
handler would interrupt the handler.

The bounded-timeout path reuses the existing `gbl_cpu_wait_halted` budget
mechanism: when `intrwait_active` is set and a pending interrupt cannot be taken
(`CPSR.I=1` or `IME=0`), the wait must not return immediately on pending (that
would busy-loop without charging cycles); it advances time toward the next live
event or the budget horizon and ends with the existing
`GBL_RUN_TIMEOUT` / `GBL_RUN_REASON_CYCLE_BUDGET` /
`GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT` result. No new stop reason or power cause is
required.

**Primary recommendation:** Implement per-service planners that produce a
`gbl_hle_plan` tagged with the service; keep the CpuSet plan/executor body
untouched behind a dispatcher; add `intrwait_active`/`intrwait_flags` to
`gbl_cpu_state`; force `IME=1` with a data slot; read/write the flag word with a
fixed-address IWRAM helper; and place the completion check after the boundary
sampler and before decode, gated on `!asynchronous_irq && !irq_trampoline_active`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| `Halt` power-state transition | CPU / machine core (`src/cpu.c` executor) | Machine power state (`src/machine.c`) | The HLE SWI is a decode-time CPU action; the power state and wake path already live in the CPU run loop. |
| `IntrWait`/`VBlankIntrWait` wait state | CPU core (`src/cpu.c` plan/executor + run loop) | Machine IME/IF/IE (`src/machine.c`) | The wait is a CPU execution state that observes guest memory and the interrupt controller. |
| Flag word at `0x03007FF8` | CPU core helper (IWRAM) | Guest IRQ handler (writes it) | The flag word is plain IWRAM; the guest handler owns the serviced-bit update, the HLE service owns the discard/clear. |
| IRQ handler dispatch during wait | Phase 51 trampoline (`src/cpu.c`) | Boundary sampler | The wait must not suppress or replace the existing trampoline; it only sets the power state that lets the sampler run. |
| Per-service dispatch | HLE registry (`src/hle_services.h`) | Parity gate (`tests/gates/test_hle_parity.py`) | The registry is the closed authority; the gate pins each planner tag and a wrong-tag control. |
| `cpuset` regression | Existing CpuSet planner/executor | `cpu.hle` unit suite | The refactor must leave the CpuSet unit, cycles, trace, and register effects unchanged. |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| C17 | Apple clang 21.0.0 | Core implementation | The project is a C17 emulator; no new runtime dependency. |
| CMake | 4.4.3 (floor 3.25) | Configure/build | Canonical lane is `cmake --workflow --preset ci`. |
| Ninja | 1.13.2 | Build backend | Selected by the CI preset. |
| CTest | 4.4.3 | Test runner | Every selector is registered in `tests/core.cmake` and `tests/inventory/ci.txt`. |
| Python | 3.15.2 | Hermetic gates | `tests/gates/*.py` validate registry/parity/evidence; standard library only. |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `gbl_test_*` helpers (`tests/state_check.h`) | in-repo | Canonical state equality, digest, direct-start predicate | Every new CPU state field must be added here. |
| Hand-encoded ARM helpers (`tests/cpu_test.c`) | in-repo | Synthetic guest programs and the IRQ handler | All wait-service tests are owned synthetic images; no BIOS bytes. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Inline completion check in the run loop | A new asynchronous `HLE_WAIT_COMPLETE` unit | The async unit is more consistent with the IRQ entry/return pattern but adds a unit kind, advance branch, and preflight surface for a machine action that charges no cycles. The inline check is smaller and keeps the wait state explicit; either is defensible, but the inline check is recommended for scope. |
| Data-slot write to `0x04000208` for `IME=1` | Direct `machine->interrupt_master_enable = 1` | A direct set fails `gbl_cpu_time_preview_matches_machine` (it compares `interrupt_master_enable`) and aborts the run with `INVALID_CPU_STATE`. The data slot is required unless a time operation is added. |
| `r1 & 0x3FFF` flag mask | `r1 & 0xFFFF` | The profile's implemented IRQ source mask is `0x3FFF` (`if_ie_mask` 16383). Masking to the implemented sources is the consistent project policy; a bit outside `0x3FFF` would never be set by the machine. |

**Installation:**
```bash
# No new packages. The existing toolchain is already present.
cmake --workflow --preset ci
```

## Package Legitimacy Audit

This phase installs no external packages. The Package Legitimacy Gate protocol is
not triggered. No `npm`/PyPI/crates dependency is added; the tests use only the
existing C17 core, CMake/CTest, and the Python standard library.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none) | — | — | — | — | — | Not applicable |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### Current Code Path Map (read this session)

| Concern | Location | What it does today |
|---------|----------|--------------------|
| HLE plan struct | `src/cpu.c:144-150` | CpuSet-only fields: `source_address`, `destination_address`, `count`, `unit_width`, `fill`. |
| HLE unit struct | `src/cpu.c:153-197` | Ephemeral unit with `hle_plan`, `hle_stop_reason`, `hle_internal_cycles`, IRQ frame fields, fetch/data/result/effect arrays. |
| Planner enum | `src/cpu.c:2532-2536` | `NONE=0`, `CPUSET=1`, `IRQ=2`; macros at `2538-2540`. |
| Planner lookup | `src/cpu.c:2562-2574` | Registry tag for a registered SWI; `irq` is skipped by `GBL_HLE_NO_SWI`. |
| CpuSet planner | `src/cpu.c:2580-2660` | Reads r0/r1/r2, count/bit-26/fill decode, guard, effects. |
| SWI dispatch | `src/cpu.c:2975-3013` | Mask 0 → SVC exception; `cpuset` → CpuSet plan + sequential fetch; `none` → `HLE_SERVICE_NOT_IMPLEMENTED`; unknown → `UNSUPPORTED_HLE_SWI`. |
| IRQ entry planner | `src/cpu.c:2795-2889` | Nested refusal, handler validation, frame push via six data-write slots, async `HLE_IRQ` unit, fetch at handler. |
| IRQ entry executor | `src/cpu.c:2894-2911` | Commits `SPSR_irq`, IRQ mode + `CPSR.I`, `SP_irq -= 24`, `LR_irq = sentinel`, `irq_trampoline_active = true`. |
| IRQ return planner | `src/cpu.c:2923-2969` | Six frame reads, register effects, one CPSR-restore status effect, async `HLE_IRQ_RETURN`, no fetch. |
| Wait function | `src/cpu.c:5253-5358` | `gbl_cpu_wait_halted`: pending wake (`5280-5286`), deadlock (`5287-5294`), next event/horizon (`5296-5299`), time prepare/commit (`5307-5333`), wake-event (`5338-5350`), timeout (`5351-5356`). |
| Sentinel gate | `src/cpu.c:5559-5570` | Top-of-loop interception of `0x03007FF4` / `0x03007FF0` when `irq_trampoline_active` and the IRQ mask bit is set. |
| HALTED branch | `src/cpu.c:5747-5758` | Calls `gbl_cpu_wait_halted` when `power_state == HALTED`. |
| Boundary sampler | `src/cpu.c:5759-5808` | Samples IF/IE/IME/CPSR at a valid pipeline boundary; accepted IRQ plans the HLE trampoline when the IRQ bit is set, else the no-bios exception. |
| Decode call | `src/cpu.c:5809-5813` | `gbl_cpu_decode` after the sampler. |
| HLE executor call | `src/cpu.c:6092-6099` | Calls `gbl_cpu_hle_swi_execute` for `HLE_SWI` units. |
| Advance / epilogue | `src/cpu.c:6164-6187` | `HLE_IRQ` refills at the handler; `HLE_IRQ_RETURN` restores and resumes at `return_address - 4`, clears the pipeline and `irq_trampoline_active`; normal units retire. |
| Preview match | `src/cpu.c:4951-4997`, call at `6191` | Refuses a run whose machine time state differs from the prepared preview, including `interrupt_master_enable`. |
| Boot state | `src/machine.c:5982-6001` | Applies `SP_irq/SP_svc/SP_usr`, clears the flag word and handler pointer once after reset/load. |
| Power setter | `src/machine.c:5944-5955` | Public `gbl_machine_set_power_state`; accepts RUNNING/HALTED/STOPPED. |
| CPU reset | `src/machine.c:5843-5845` | `machine->cpu = (gbl_cpu_state){ 0 };` then `cpsr = 0x000000DF`, `execution_address = 0x08000000`. |
| Registry | `src/hle_services.h:18-24` | Six rows; `halt`/`intrwait`/`vblankintrwait` currently tag `none`. |

Verbatim discrete values that constrain the design:

- `src/cpu.c:18` — `#define GBL_CPU_CPSR_I UINT32_C(0x00000080)`
- `src/cpu.c:35` — `#define GBL_HLE_DISPATCH_CYCLES UINT64_C(4)`
- `include/gamebloke/gamebloke.h:341` — `GBL_MACHINE_POWER_HALTED = 1,`
- `include/gamebloke/gamebloke.h:635-638` —
  `#define GBL_HLE_SERVICE_HALT UINT32_C(1u << 2)`,
  `#define GBL_HLE_SERVICE_INTRWAIT UINT32_C(1u << 3)`,
  `#define GBL_HLE_SERVICE_VBLANKINTRWAIT UINT32_C(1u << 4)`,
  `#define GBL_HLE_SERVICE_IRQ UINT32_C(1u << 5)`
- `include/gamebloke/gamebloke.h:654-655` —
  `#define GBL_HLE_BOOT_FLAG_WORD_ADDRESS UINT32_C(0x03007FF8)`,
  `#define GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS UINT32_C(0x03007FFC)`
- `include/gamebloke/gamebloke.h:669` — `GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT = 5`
- `src/cpu.c:5261-5263` — the existing wake condition:
  ```c
  const uint16_t pending = (uint16_t)(machine->interrupt_flags &
                                      machine->interrupt_enable &
                                      UINT16_C(0x3FFF));
  ```
- `src/hle_services.h:19-24` — the closed registry rows:
  ```c
  X(cpuset, swi, 11u, GBL_HLE_SERVICE_CPUSET, cpuset) \
  X(cpufastset, swi, 12u, GBL_HLE_SERVICE_CPUFASTSET, none) \
  X(halt, swi, 2u, GBL_HLE_SERVICE_HALT, none) \
  X(intrwait, swi, 4u, GBL_HLE_SERVICE_INTRWAIT, none) \
  X(vblankintrwait, swi, 5u, GBL_HLE_SERVICE_VBLANKINTRWAIT, none) \
  X(irq, irq, GBL_HLE_NO_SWI, GBL_HLE_SERVICE_IRQ, irq)
  ```
- `src/cpu.c:144-150` — the plan struct to extend:
  ```c
  typedef struct gbl_hle_plan {
      uint32_t source_address;
      uint32_t destination_address;
      uint32_t count;
      uint8_t unit_width;
      bool fill;
  } gbl_hle_plan;
  ```

### Pattern 1: Per-service plan/executor dispatch (HLE-20)

**What:** Replace the unconditional CpuSet planner call with a switch on the
registry planner tag. Each service gets its own plan function; a dispatcher
routes the commit-time executor. The CpuSet body is unchanged.

**When to use:** Every new SWI service; `cpuset` must stay byte-identical.

**Recommended shape:**
```c
/* src/cpu.c: extend the plan with a service tag. Move the planner enum
 * definition above this struct (it is currently at 2532); C cannot use a
 * forward-declared enum as a complete struct member. */
typedef struct gbl_hle_plan {
    gbl_hle_planner planner;      /* new */
    uint16_t wait_flags;          /* new: r1 & 0x3FFF */
    uint16_t flag_word_after;     /* new: value to write at entry */
    bool wait_write;              /* new: discard or immediate clear */
    bool wait_immediate;          /* new: r0==0 and flag already matched */
    uint32_t source_address;
    uint32_t destination_address;
    uint32_t count;
    uint8_t unit_width;
    bool fill;
} gbl_hle_plan;
```

```c
/* src/cpu.c: the dispatch switch gains three cases; the CpuSet case is textually
 * unchanged apart from the planner tag being set inside its plan function. */
switch (gbl_cpu_hle_service_planner(service)) {
case GBL_HLE_PLANNER_CPUSET:   /* existing case, unchanged */
case GBL_HLE_PLANNER_HALT:
case GBL_HLE_PLANNER_INTRWAIT:
case GBL_HLE_PLANNER_VBLANKINTRWAIT:
    unit->kind = GBL_CPU_UNIT_HLE_SWI;
    if (!gbl_cpu_hle_plan_<service>(machine, unit)) { ... }
    if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
        !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, thumb)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
    }
    return true;
case GBL_HLE_PLANNER_NONE:
default: /* named not-implemented stop, unchanged */
}
```

```c
/* src/cpu.c: keep the CpuSet body intact behind a dispatcher. */
static bool gbl_cpu_hle_swi_execute(gbl_machine *machine,
                                    const gbl_cpu_unit *unit,
                                    const gbl_machine_time_preview *preview)
{
    switch (unit->hle_plan.planner) {
    case GBL_HLE_PLANNER_CPUSET:
        return gbl_cpu_hle_swi_execute_cpuset(machine, unit, preview);
    case GBL_HLE_PLANNER_HALT:
        return gbl_cpu_hle_swi_execute_halt(machine, unit);
    case GBL_HLE_PLANNER_INTRWAIT:
    case GBL_HLE_PLANNER_VBLANKINTRWAIT:
        return gbl_cpu_hle_swi_execute_intrwait(machine, unit);
    case GBL_HLE_PLANNER_IRQ:
    case GBL_HLE_PLANNER_NONE:
    default:
        return false;
    }
}
```
The CpuSet planner must set `plan->planner = GBL_HLE_PLANNER_CPUSET;` at its
start; that is the only CpuSet source change. The existing `cpu.hle` suite (95
assertions) and `cpu.hle.determinism` are the byte-identical regression proof.

**Registry and gate changes:** `src/hle_services.h` tags `halt` → `halt`,
`intrwait` → `intrwait`, `vblankintrwait` → `vblankintrwait`.
`tests/gates/test_hle_parity.py` `PLANNERS` gains the three entries; add one
wrong-tag negative control per new planner (mirroring
`test_irq_planner_tag_fails`).

### Pattern 2: Persistent wait state and completion check (HLE-19)

**What:** Add two fields to `gbl_cpu_state` (after `irq_return_address`):
```c
/* Set by an IntrWait/VBlankIntrWait plan that entered the wait state; cleared
 * by the flag-word completion. */
bool intrwait_active;
uint16_t intrwait_flags;
```
`machine->cpu = (gbl_cpu_state){ 0 };` on reset already clears them. They must be
added to the canonical state comparison, the direct-start predicate, the digest,
and the `CHECK_CPU_FIELD` mutation test (see Validation Architecture).

**Plan/executor for `IntrWait`:**
```c
/* Plan (decode time, no mutation): */
const uint32_t discard = gbl_cpu_read_register(cpu, 0, addr, NORMAL);
const uint16_t flags = (uint16_t)(gbl_cpu_read_register(cpu, 1, addr, NORMAL) &
                                  UINT16_C(0x3FFF));
const uint16_t flag_word = gbl_cpu_hle_flag_word(machine); /* direct IWRAM */
const bool immediate = discard == 0u && (flag_word & flags) != 0u;
plan->planner = vblank ? GBL_HLE_PLANNER_VBLANKINTRWAIT
                       : GBL_HLE_PLANNER_INTRWAIT;
plan->wait_flags = flags;
plan->wait_write = discard != 0u || immediate;
plan->flag_word_after = (uint16_t)(flag_word &
    (uint16_t)~(plan->wait_write ? flags : 0u));
plan->wait_immediate = immediate;
/* IME=1 must be a data slot, not a direct machine set (see Pattern 4). */
if (!gbl_cpu_add_data_write_slot(unit, UINT32_C(0x04000208), 2u, 1u)) {
    return false;
}
unit->hle_internal_cycles = GBL_HLE_DISPATCH_CYCLES;
```
```c
/* Execute (commit time): */
if (plan->wait_write) {
    gbl_cpu_hle_write_flag_word(machine, plan->flag_word_after);
}
if (!plan->wait_immediate) {
    machine->cpu.intrwait_active = true;
    machine->cpu.intrwait_flags = plan->wait_flags;
    machine->power_state = GBL_MACHINE_POWER_HALTED;
}
return true;
```
`VBlankIntrWait` calls the same planner with `discard = 1`, `flags = 1`; it must
not read r0/r1 and must not duplicate the wait logic.

**Completion check placement (critical):** insert after the boundary sampler
block (`src/cpu.c:5759-5808`) and before `gbl_cpu_decode` (`5809`):
```c
if (!asynchronous_irq && !machine->cpu.irq_trampoline_active &&
    machine->cpu.intrwait_active) {
    const uint16_t flag_word = gbl_cpu_hle_flag_word(machine);
    const uint16_t matched =
        (uint16_t)(flag_word & machine->cpu.intrwait_flags);
    if (matched != 0u) {
        gbl_cpu_hle_write_flag_word(
            machine, (uint16_t)(flag_word & (uint16_t)~matched));
        machine->cpu.intrwait_active = false;
        machine->cpu.intrwait_flags = 0u;
        /* fall through to decode */
    } else {
        machine->power_state = GBL_MACHINE_POWER_HALTED;
        continue; /* re-enter the HALTED branch */
    }
}
```
Why this exact position:
- **Before the boundary sampler is wrong.** After `wait_halted` wakes on a
  pending IRQ, the sampler is what plans the trampoline entry. A completion
  check before it would see no flag-word match (the handler has not run yet),
  re-halt, and starve the handler.
- **During the handler is wrong.** The handler runs with
  `irq_trampoline_active == true`; the check must not halt mid-handler.
- **While an async IRQ unit is planned is wrong.** The sentinel epilogue sets
  `asynchronous_irq = true`; the check must skip that iteration and run on the
  next one, after the epilogue has restored CPSR and cleared the pipeline.
- The check charges no cycles and emits no instruction record; the wait cycles
  were already charged by `wait_halted`, so there is no double charge.

**Flag-word helpers:** add a fixed-address 16-bit IWRAM reader/writer next to
`gbl_cpu_hle_handler_word` (`src/cpu.c:2665-2674`). Derive the offset from
`GBL_HLE_BOOT_FLAG_WORD_ADDRESS` so the boot-state clear, the planner, and the
completion cannot drift. Use `gbl_bus_project_write_lane(machine, address, lane,
2u)` per byte for the write (the CpuSet executor's non-timing pattern), or a
direct IWRAM byte write; both are outside the compared time state. Do not use a
32-bit write: the contract is a 16-bit flag word, and the upper two bytes of the
32-bit IWRAM word must be preserved.

### Pattern 3: `Halt` maps to the existing HALTED state (HLE-18)

**What:** The Halt planner charges the dispatch and schedules the normal
sequential fetch. The executor either:
- **recommended:** reads `pending = IF & IE & 0x3FFF`; if `pending != 0`, do not
  enter HALT (true immediate return, matching the FEATURES.md guidance); else
  set `power_state = HALTED`; or
- sets `HALTED` unconditionally and lets `wait_halted`'s existing pending branch
  (`5280-5286`) return immediately with `power_cause = WAKE_PENDING` and
  `wait_cycles = 0`.

Either is consistent with the locked decision. The recommended form is clearer
for the "already pending" success criterion and avoids a transient HALTED state.
Do not touch `IF`, `IE`, `IME`, or `CPSR`. Do not model `HALTCNT`.

The existing `wait_halted` wake condition already ignores `IME` and `CPSR.I`:
`pending = IF & IE & 0x3FFF` (`5261-5263`), then it sets RUNNING and returns
(`5280-5286`). That is exactly HLE-18; no new wake loop is needed.

### Pattern 4: `IME=1` must be a data slot, not a direct set

`gbl_cpu_time_preview_matches_machine` (`src/cpu.c:4951-4997`) compares
`machine->interrupt_master_enable` to the prepared preview (`4962-4963`). The
generic data-slot loop executes the write with `gbl_bus_write` before the HLE
executor (`6047-6049`), and `gbl_cpu_build_time_operations` has already applied
the same operation to the preview (`4752-4776`). A direct assignment in the
executor would make the machine and preview disagree and abort the run with
`INVALID_CPU_STATE`. Use `gbl_cpu_add_data_write_slot(unit, 0x04000208, 2u, 1u)`.
The write emits a normal bus trace record, which is faithful: the BIOS writes
`REG_IME`. The Phase 51 trampoline's must-not tests (no `REG_IME` record) are
unaffected because that path never executes this planner.

### Pattern 5: Bounded timeout for a masked `CPSR.I=1` wait

`gbl_cpu_wait_halted` currently returns immediately whenever `pending != 0`
(`5280-5286`). For `IntrWait`, a pending interrupt that cannot be taken must not
wake the wait; otherwise the loop spins without charging cycles. Gate the pending
wake:
```c
if (pending != 0u) {
    const bool intrwait_blocked =
        machine->cpu.intrwait_active &&
        (((machine->cpu.cpsr & GBL_CPU_CPSR_I) != 0u) ||
         machine->interrupt_master_enable == 0u);
    if (!intrwait_blocked) {
        /* existing wake: RUNNING, wake_cycle, wake_source_mask, WAKE_PENDING */
        return true;
    }
    /* fall through: advance time toward the next event or the horizon */
}
```
Then the existing path advances to the next live event or the budget horizon and
ends at `5351-5356` with `GBL_RUN_TIMEOUT` / `GBL_RUN_REASON_CYCLE_BUDGET` /
`GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT`. The profile already pins
`timeout_policy: "cycle-budget-timeout"` and `timeout_reason_code: 2`
(`profiles/agb-hle.json:384-385`), so this is the named wait-timeout stop the
decision asked for. If there is no live event at all, the existing
`HALT_DEADLOCK` path (`5287-5294`) is the named deadlock stop; a normal machine
carries the recurring PPU boundary event, so the budget timeout is reachable in
tests.

### Recommended Project Structure (files to touch)

```
src/
├── cpu.c              # plan struct, planner enum move, planners/executors,
│                      # dispatcher, wait state, completion check, wait gate
├── hle_services.h     # halt/intrwait/vblankintrwait planner tags
├── machine.c          # no production change expected (boot state/power already)
include/gamebloke/
└── gamebloke.h        # gbl_cpu_state intrwait_active/intrwait_flags (if placed
                       # in the public struct; it is already public state)
tests/
├── cpu_test.c         # hle.wait group, handler fixture, state-field coverage
├── state_check.h      # equal/direct-start/digest for the new fields
├── core.cmake         # register cpu.hle.wait
├── inventory/ci.txt   # cpu.hle.wait core,cpu,unit
└── gates/
    ├── test_hle_parity.py   # PLANNERS entries + wrong-tag controls
    └── phase41_measure.py   # only if a new stop reason is added (recommended: none)
contracts/
├── hle-services.json  # implemented return text for the three services
└── hle-evidence.json  # add "cpu.hle.wait"
docs/
└── profile-agb-hle.md # BIOS provider narrative: waits implemented; cpufastset
                       # is the remaining registered-but-unimplemented service
```

### Anti-Patterns to Avoid

- **Running the completion check before the boundary sampler:** starves the
  handler; the wait re-halts forever.
- **Running the completion check while `irq_trampoline_active`:** halts the
  handler mid-execution.
- **Directly assigning `interrupt_master_enable`:** fails the preview match.
- **Waiting on `IF & IE` as the `IntrWait` completion condition:** the contract
  is the `0x03007FF8` flag word; a handler that acks `IF` but never writes the
  flag word must hang/time out exactly as hardware does.
- **Synthesizing the flag-word write in the trampoline:** the guest handler owns
  it (Phase 51 contract).
- **Setting `IE` or `CPSR.I` for the wait:** the locked decision preserves
  `CPSR.I`, does not set `IE`, and forces only `IME=1`.
- **Letting `VBlankIntrWait` fork the wait logic:** it must be `IntrWait(1,1)`.
- **Changing the CpuSet body:** only the planner tag assignment is allowed.
- **Adding a new stop reason/power cause for the timeout:** the existing
  `CYCLE_BUDGET`/`WAIT_TIMEOUT` names already satisfy the decision and avoid
  enum/parity/runner churn.
- **Modifying `profiles/agb-hle.json`'s `irq_input_power_policy`:** the profile
  doc table is byte-synced by `CheckProfile.cmake`; the existing
  `timeout_policy`/`halt_wake_*` fields already cover this phase.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| HALT wake condition | A second wait loop or polling loop | `gbl_cpu_wait_halted` (`5253-5358`) | It already implements `(IF & IE) != 0`, event/horizon advance, deadlock, timeout, and audio capture. |
| IRQ handler dispatch during the wait | A new handler invocation path | Phase 51 trampoline + boundary sampler (`5759-5808`) | The trampoline owns frame push/pop, CPSR restore, pointer validation, and nested refusal. |
| IME write | Direct state assignment | `gbl_cpu_add_data_write_slot(..., 0x04000208, 2u, 1u)` | Keeps the time preview and machine consistent. |
| Flag-word memory access | Bus-timed read/write with new operations | Fixed-address IWRAM helper + `gbl_bus_project_write_lane` | The flag word is plain IWRAM; the project's HLE memory effects are non-timing. |
| Per-service dispatch | Branching inside the CpuSet planner | Registry planner tag + switch | The registry is the closed authority and the parity gate pins it. |
| Timeout policy | A new watchdog or host clock | Existing cycle budget + `WAIT_TIMEOUT` | Deterministic and already serialized by the runner. |
| Test handler | A compiled synthetic ROM with a BIOS-like blob | Hand-encoded ARM words in an owned synthetic image | No BIOS bytes; consistent with the existing `hle.irq` fixture. |

**Key insight:** every primitive this phase needs already exists in the Phase 51
seam. The risk is ordering (completion vs. sampler vs. handler) and state
accounting (preview match, cycle charge, wait state coverage), not missing
technology.

## Runtime State Inventory

This phase is an internal dispatch refactor plus new CPU state; it is not a
rename or data migration. Explicit answers:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | None. No database, collection, user id, or serialized key carries a renamed string. The flag word is guest IWRAM reset by the existing boot state. | None. |
| Live service config | None. No n8n/Datadog/Tailscale/Cloudflare configuration is involved. | None. |
| OS-registered state | None. No Task Scheduler, launchd, systemd, or pm2 registration is involved. | None. |
| Secrets/env vars | None. No secret key or env var name changes. | None. |
| Build artifacts | None carry the old dispatch shape. The `cpu_test` binary is rebuilt; no installed package/egg-info/Docker tag embeds it. | Rebuild only. |

**Canonical question:** after every source file is updated, no runtime system
holds a stale copy of this dispatch or wait state; the machine is reset per run
and the state is in-memory only.

## Common Pitfalls

### Pitfall 1: Completion check before the boundary sampler
**What goes wrong:** the wait wakes on a pending IRQ, the completion check sees
no flag-word match (handler has not run), re-halts, and the handler never runs.
**Why it happens:** the flag word is updated by the handler, not by the sampler.
**How to avoid:** place the check after the sampler and before decode.
**Warning signs:** a `hle.wait` test loops to the cycle budget with zero handler
counter increments.

### Pitfall 2: Completion check while the handler is active
**What goes wrong:** the check halts mid-handler, corrupting the handler's
execution and the trampoline frame.
**Why it happens:** `intrwait_active` stays true while the handler runs.
**How to avoid:** gate on `!machine->cpu.irq_trampoline_active` and
`!asynchronous_irq`.
**Warning signs:** the handler counter increments partially or the epilogue never
runs.

### Pitfall 3: Direct `IME` assignment
**What goes wrong:** the run aborts with `INVALID_CPU_STATE` at the preview match.
**Why it happens:** `gbl_cpu_time_preview_matches_machine` compares
`interrupt_master_enable`.
**How to avoid:** use a data-slot write.
**Warning signs:** `result.reason == GBL_RUN_REASON_INVALID_CPU_STATE` right
after the IntrWait unit.

### Pitfall 4: Busy-loop on a masked pending interrupt
**What goes wrong:** `wait_halted` returns immediately on `pending != 0`, the
sampler refuses the IRQ (`CPSR.I=1`/`IME=0`), the completion re-halts, and the
loop spins without charging cycles, so the budget never trips.
**Why it happens:** the pending wake is unconditional today.
**How to avoid:** gate the pending wake on `intrwait_active` serviceability
(Pattern 5).
**Warning signs:** a hung test that never reaches the cycle budget.

### Pitfall 5: `r0=0` immediate path enters the wait
**What goes wrong:** the service waits even though the flag is already set.
**Why it happens:** the plan computes `immediate` but the executor still sets
`HALTED`.
**How to avoid:** `if (!plan->wait_immediate) { set wait state; }`.
**Warning signs:** `wait_cycles > 0` on the immediate test; the handler runs when
it should not.

### Pitfall 6: `VBlankIntrWait` reads r0/r1
**What goes wrong:** the wrapper honors caller registers instead of `(1,1)`.
**Why it happens:** copying the IntrWait planner without overriding the
arguments.
**How to avoid:** a single shared planner with explicit `discard`/`flags`
arguments; VBlank passes `1,1`.

### Pitfall 7: CpuSet behavior drifts during the refactor
**What goes wrong:** a "cleanup" changes the CpuSet plan fields, cycle charge,
register effects, or fetch scheduling.
**Why it happens:** editing the shared plan/executor instead of adding a tag and
a dispatcher.
**How to avoid:** keep the CpuSet planner/executor body byte-identical; the
existing `cpu.hle` (95 assertions) and `cpu.hle.determinism` suites are the gate.
**Warning signs:** `cpu.hle` failures or a changed `cpuset` trace/cycle count.

### Pitfall 8: New CPU state not covered by canonical comparison
**What goes wrong:** a determinism test misses a wait-state difference.
**Why it happens:** `intrwait_active`/`intrwait_flags` are not added to
`gbl_test_cpu_equal`, the digest, the direct-start predicate, and
`CHECK_CPU_FIELD`.
**How to avoid:** update all four in the same change.
**Warning signs:** the "canonical equality and digest cover every CPU field"
test passes while a wait-state mutation is undetected.

### Pitfall 9: Completion clears the upper half of the 32-bit word
**What goes wrong:** a 32-bit write to `0x03007FF8` zeroes bytes above the
16-bit flag word (and may overwrite the sentinel-adjacent word semantics).
**Why it happens:** using a word write instead of the contract's 16-bit access.
**How to avoid:** write only the low two bytes; preserve the upper two.

### Pitfall 10: Treating a wait inside an IRQ handler as supported
**What goes wrong:** an `IntrWait` executed by the guest handler sets HALTED
while `irq_trampoline_active` is true; the completion check is gated off, so the
wait cannot complete and ends in the bounded timeout.
**Why it happens:** nested waits are outside this phase's scope.
**How to avoid:** document it as unsupported/bounded; optionally refuse it with
the existing `GBL_CPU_STOP_HLE_IRQ_NESTED` reason in the planner (see Open
Questions).
**Warning signs:** a handler that calls `VBlankIntrWait` never returns.

## Code Examples

### Existing wake condition (verified)
```c
/* src/cpu.c:5261-5263 */
const uint16_t pending = (uint16_t)(machine->interrupt_flags &
                                    machine->interrupt_enable &
                                    UINT16_C(0x3FFF));
```

### Existing pending wake (verified)
```c
/* src/cpu.c:5280-5286 */
if (pending != 0u) {
    machine->power_state = GBL_MACHINE_POWER_RUNNING;
    run_result->wake_cycle = machine->master_cycles;
    run_result->wake_source_mask = pending;
    run_result->power_cause = GBL_CPU_POWER_CAUSE_WAKE_PENDING;
    return true;
}
```

### Existing timeout result (verified)
```c
/* src/cpu.c:5351-5356 */
if (target == horizon) {
    run_result->termination = GBL_RUN_TIMEOUT;
    run_result->reason = GBL_RUN_REASON_CYCLE_BUDGET;
    run_result->power_cause = GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT;
    return false;
}
```

### Flag-word helper (proposed)
```c
/* Fixed-address 16-bit IWRAM access; offset derives from the pinned constant. */
static uint16_t gbl_cpu_hle_flag_word(const gbl_machine *machine)
{
    const size_t offset = (size_t)(GBL_HLE_BOOT_FLAG_WORD_ADDRESS -
                                   UINT32_C(0x03000000));
    return (uint16_t)((uint16_t)machine->iwram[offset] |
                      ((uint16_t)machine->iwram[offset + 1u] << 8u));
}

static void gbl_cpu_hle_write_flag_word(gbl_machine *machine, uint16_t value)
{
    (void)gbl_bus_project_write_lane(machine,
                                     GBL_HLE_BOOT_FLAG_WORD_ADDRESS,
                                     (uint8_t)(value & UINT16_C(0x00FF)),
                                     (uint8_t)GBL_CPU_HALF_WIDTH);
    (void)gbl_bus_project_write_lane(machine,
                                     GBL_HLE_BOOT_FLAG_WORD_ADDRESS + 1u,
                                     (uint8_t)(value >> 8u),
                                     (uint8_t)GBL_CPU_HALF_WIDTH);
}
```

### Synthetic handler fixture sketch (test-only, no BIOS bytes)
The `hle.wait` fixture installs an ARM handler at EWRAM `0x02000000` and the
pointer word at IWRAM `0x03007FFC`. The handler uses only saved registers
(`r0-r3`, `r12`; the trampoline saves/restores them) and returns with `BX LR`.
One workable shape:
```asm
; r12 pre-set by the test to the counter address (saved/restored by the trampoline)
LDR   r0, [r12]          ; E59C0000
ADD   r0, r0, #1         ; E2800001
STR   r0, [r12]          ; E58C0000
MOV   r1, #0x03000000    ; E3A01C03
ADD   r1, r1, #0x7F00    ; E2811C7F
ADD   r1, r1, #0xF8      ; E28110F8
MOV   r2, #1             ; E3A02001  (or #3 for the multi-bit test)
STRH  r2, [r1]           ; E1C120B0  ; OR the serviced bits into 0x03007FF8
MOV   r3, #0x04000000    ; E3A03C04
ADD   r3, r3, #0x200     ; E2833C02
ADD   r3, r3, #0x02      ; E2833002
STRH  r2, [r3]           ; E1C320B0  ; ack IF bit(s)
BX    LR                 ; E12FFF1E
```
The planner should verify these encodings against the existing hand-encoded ARM
helpers in `tests/cpu_test.c`; the exact encodings are test-only and can be
adjusted. The two-phase test pattern (run the SWI with `unit_limit=1`, then set
`IF`/`IE` between runs, then run the wait) is the simplest deterministic way to
control when the IRQ becomes pending without a timer/PPU event.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| One hardcoded CpuSet planner for every registered SWI | Per-service registry planner tags + per-service plan/executor | Phase 50 (registry) / Phase 51 (`irq`) / this phase (waits) | New services cannot inherit CpuSet count/bit-26/`r3` semantics. |
| `no-bios-irq` terminal stop | Phase 51 trampoline dispatches the guest handler | Phase 51 | The wait services can let the handler run. |
| `HALTED` set only by the public setter | `Halt`/`IntrWait` set the power state from the HLE executor | This phase | The game loop's wait services become guest-reachable. |

**Deprecated/outdated:**
- The ARCHITECTURE.md draft that sets `CPSR.I=1` for the wait and says the
  handler does not run is overridden by the SUMMARY.md "Corollary conflict"
  resolution (preserve `CPSR.I`, handler runs). Do not implement the draft.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The completion check should be an inline run-loop action charging zero cycles, not a new async unit. | Architecture Patterns 2 | A different mechanism could be required if trace/preflight fidelity is demanded for the flag-word write; the inline check is simpler but untraced. |
| A2 | `IME=1` is written as a 16-bit data slot to `0x04000208`. | Patterns 2/4 | If the planner instead assigns the field directly, the preview match aborts the run. |
| A3 | `r1` is masked to `0x3FFF`; a zero masked mask waits and ends in the bounded timeout. | Patterns 2/5 | A different mask or a named refusal would change the contract/tests; no requirement pins the zero-mask case. |
| A4 | `IntrWait` preserves all registers (no `r0-r4`/`ip` clobber effects) as a project-selected choice. | Patterns 2 | The sources conflict on clobbering; the project has not required a register-effect policy. |
| A5 | A wait inside an IRQ handler is unsupported and ends in the bounded timeout. | Pitfall 10 | A nested-wait refusal would need a named stop and tests; out of the stated success criteria. |
| A6 | The Halt immediate-pending path skips `HALTED` (recommended) or may use the existing `WAKE_PENDING` wake. | Pattern 3 | Either satisfies the locked decision; the observable wake fields differ. |
| A7 | The flag word is 16-bit; the upper two bytes of the 32-bit IWRAM word are preserved. | Pattern 2 | A 32-bit write would change the adjacent word and violate the 16-bit contract. |
| A8 | The `CPSR.I=1` bound reuses `CYCLE_BUDGET`/`WAIT_TIMEOUT` with no new enum. | Pattern 5 | A new stop reason would require enum/parity/runner/gate updates. |
| A9 | The synthetic handler may write the serviced bits directly (not a read-modify-write OR) because the test controls the initial flag word. | Code Examples | A true OR is closer to the decided wording; the test can add the read-modify-write if desired. |
| A10 | `profiles/agb-hle.json` stays unchanged; wait semantics live in the contract return text and the profile narrative. | Recommended structure | Changing the profile policy table would require a matching doc-table update. |
| A11 | Golden Sun's handler writes `0x03007FF8`; unverified. | Open Questions | If it does not, `VBlankIntrWait` hangs and the next stop must be recorded honestly (Phase 54). |

## Open Questions (RESOLVED)

1. **Zero `r1` mask policy** (RESOLVED)
   - What we know: GBATEK says only the low 16 bits are meaningful; the project
     implements IF/IE bits `0x3FFF`. A zero mask can never complete.
   - What's unclear: whether a zero mask should be a named refusal or a bounded
     timeout.
   - Recommendation: bounded timeout (reuses the existing budget mechanism, no
     new enum); document it in the contract return text.

2. **Wait inside an IRQ handler** (RESOLVED)
   - What we know: the handler runs with `irq_trampoline_active=true`; the
     completion check is gated off during that window.
   - What's unclear: whether to refuse it with `GBL_CPU_STOP_HLE_IRQ_NESTED` or
     let it time out.
   - Recommendation: document it as unsupported and bounded; do not add a new
     stop reason in this phase.

3. **Halt immediate-pending observability** (RESOLVED)
   - What we know: both "skip HALTED" and "set HALTED, wake pending" satisfy the
     contract.
   - What's unclear: whether the test should assert `power_cause = WAKE_PENDING`
     or `NONE`.
   - Recommendation: skip `HALTED` (true immediate return) and assert
     `wait_cycles == 0` and `IF` unchanged; the existing `wait_halted` pending
     branch still covers externally-set HALTED machines.

4. **Golden Sun handler behavior** (RESOLVED)
   - What we know: the local replay's handler pointer and flag-word behavior are
     unverified (SUMMARY.md gaps).
   - What's unclear: whether the handler writes `0x03007FF8`.
   - Recommendation: implement the honest contract; a handler that only acks
     `IF` must hang/time out, and Phase 54 records the next stop rather than
     synthesizing the write.

5. **Profile policy field for IntrWait** (RESOLVED)
   - What we know: `irq_input_power_policy` already pins `halt_wake_condition`,
     `halt_wake_mask_independent`, `timeout_policy`, and `timeout_reason_code`.
   - What's unclear: whether a future phase wants explicit `intrwait_*` fields.
   - Recommendation: do not add them now; the profile table is doc-synced and the
     contract/narrative can carry the wait semantics.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CMake | Configure/build/test | ✓ | 4.4.3 | — (floor 3.25) |
| Ninja | Build | ✓ | 1.13.2 | — |
| C compiler (Apple clang) | Core/test build | ✓ | 21.0.0 | — |
| CTest | Selector/gate runs | ✓ | 4.4.3 | — |
| Python 3 | Hermetic gates | ✓ | 3.15.2 | — |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** none. The arm-toolchain diagnostics
selectors remain skipped as in Phase 51; they are not required for this phase.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | CTest + in-repo TAP `cpu_test` selectors; Python `unittest` gates |
| Config file | `tests/core.cmake`, `tests/inventory/ci.txt`, `CMakePresets.json` |
| Quick run command | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.wait` |
| Full suite command | `cmake --workflow --preset ci` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| HLE-18 | `Halt` enters HALTED when no pending interrupt; wakes on `(IE & IF) != 0` with `CPSR.I=1` and `IME=0`; returns immediately when pending; `IF` unchanged. | unit | `build/ci/cpu_test hle.wait` | ❌ Wave 0 (new group) |
| HLE-19 | `IntrWait` preserves `CPSR.I`, does not set `IE`, forces `IME=1`, waits on `0x03007FF8` while the handler runs, clears matched bits, completes `r0=0`; `VBlankIntrWait` is `IntrWait(1,1)`; `CPSR.I=1` ends in `WAIT_TIMEOUT`. | unit | `build/ci/cpu_test hle.wait` | ❌ Wave 0 (new group) |
| HLE-20 | Each service has its own plan/executor; `cpuset` byte-identical; registry planner tags pinned. | unit + gate | `build/ci/cpu_test hle`, `build/ci/cpu_test hle.irq`, `ctest --test-dir build/ci -R "gates\\.hle\\.parity\\.unit"` | ✅ existing suites must pass unchanged; new `hle.wait` control |
| HLE-20 | Evidence manifest/inventory registration. | gate | `ctest --test-dir build/ci -R "gates\\.hle\\.evidence\\.unit"` | ✅ existing; add `cpu.hle.wait` |

### Sampling Rate
- **Per task commit:** `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.wait` (plus `hle` and `hle.irq` for the refactor).
- **Per wave merge:** `cmake --workflow --preset ci`.
- **Phase gate:** full suite green before `/gsd-verify-work`; specifically `cpu.hle`, `cpu.hle.irq`, `cpu.hle.wait`, `gates.hle.parity.unit`, `gates.hle.evidence.unit`, `hle.lint`, `profile.lint.agb-hle`, `hle.determinism`, `hle.runner.cpuset`.

### Wave 0 Gaps
- [ ] `tests/cpu_test.c` — add `hle_wait_functions[]` and `CPU_TEST_GROUP("hle.wait", N, ...)`; the declared `N` must equal the actual `test_case` count.
- [ ] `tests/state_check.h` — add `intrwait_active`/`intrwait_flags` to `gbl_test_cpu_equal` (`449-524`), `gbl_test_cpu_is_direct_start` (`526-560`), and the CPU digest (`735-793`).
- [ ] `tests/cpu_test.c` — add `CHECK_CPU_FIELD(changed.cpu.intrwait_active = true);` and `CHECK_CPU_FIELD(changed.cpu.intrwait_flags = 1u);` near `622-624`.
- [ ] `tests/core.cmake` — add `hle.wait` to the selector foreach (`434-440`).
- [ ] `tests/inventory/ci.txt` — add `cpu.hle.wait core,cpu,unit` after `cpu.hle.irq` (`128`).
- [ ] `contracts/hle-evidence.json` — add `"cpu.hle.wait"` after `"cpu.hle.irq"` (`19-29`).
- [ ] No framework install required; the existing `cpu_test`/CTest lane covers the phase.

## Security Domain

`security_enforcement` is enabled (`workflow.security_enforcement: true`,
ASVS level 1), so this section applies.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No authentication surface. |
| V3 Session Management | no | No session surface. |
| V4 Access Control | yes | The HLE mask gates every service; mask 0 stays byte-identical; the runner provider list is bounded and resolves only registered names. |
| V5 Input Validation | yes | Guest `r0`/`r1` are masked (`r1 & 0x3FFF`); the flag-word address and IME address are fixed constants, not guest pointers; the handler pointer is validated by Phase 51; the wait is bounded by the cycle budget. |
| V6 Cryptography | no | No cryptography. Never hand-roll. |

### Known Threat Patterns for the GBA HLE stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Hostile guest `r1` mask causes an unbounded wait (DoS) | Denial of Service | Mask to implemented bits and bound the wait with the existing cycle budget (`WAIT_TIMEOUT`). |
| Handler acks `IF` but never writes the flag word | Denial of Service | Wait on the flag word, not `IF`; bounded timeout. |
| Guest handler writes arbitrary IWRAM | Tampering | IWRAM is guest memory; the HLE service only touches the fixed flag word. |
| Mask bypass via a non-registered SWI | Elevation of Privilege | Dispatch requires the registry mask bit; unknown services stop with `UNSUPPORTED_HLE_SWI`; mask 0 keeps the SVC path. |
| Re-entrant IRQ overwrites the trampoline frame | Tampering | Phase 51 nested refusal (`GBL_CPU_STOP_HLE_IRQ_NESTED`). |
| Wait inside an IRQ handler | Denial of Service | Out of scope; bounded timeout; document it. |
| Timeout/stop reason laundering in the runner | Repudiation | The runner serializes `power_cause`/`wait_cycles`; the evidence gate keeps the claim honest. |

## Rights and Evidence Constraints

- **No Nintendo BIOS bytes, no BIOS file, no save access, no private content in
  public CI.** This phase adds only unit tests over owned synthetic images and
  hand-encoded ARM words, consistent with the Phase 51 `hle.irq` fixture.
- The `hle.wait` tests are hermetic and public-CI safe. No commercial ROM, BIOS,
  save, or owner-private content is used.
- The service identity remains `secondary-source-qualified`; the contract
  `evidence_ceiling` stays "secondary-source-qualified identity;
  specification-based semantics; no Nintendo BIOS equivalence".
- The profile narrative must not claim compatibility, accuracy, playability,
  real-time behavior, or presentation. The Phase 49 overclaim gate scans
  `docs/profile-agb-hle.md`; keep the new prose to "implemented" behavior and
  preserve the existing non-claims.
- The profile's `bios_boot_state` and `agb` v16 pins stay unchanged.

## Sources

### Primary (HIGH confidence)
- Repository, read this session: `src/cpu.c` (wait path, planner/dispatch,
  IRQ trampoline, run loop, preview match), `src/machine.c` (boot state, power
  setter, reset, IME/IF/IE writes), `src/hle_services.h` (closed registry),
  `include/gamebloke/gamebloke.h` (state/stop/power/service constants),
  `tests/cpu_test.c`, `tests/state_check.h`, `tests/core.cmake`,
  `tests/inventory/ci.txt`, `contracts/hle-services.json`,
  `contracts/hle-evidence.json`, `tests/gates/test_hle_parity.py`,
  `tests/gates/test_hle_evidence.py`, `tests/gates/phase41_measure.py`,
  `tests/gates/phase49_evidence.py`, `tests/gates/profile_case.cmake`,
  `cmake/CheckHleServices.cmake`, `cmake/CheckProfile.cmake`,
  `profiles/agb-hle.json`, `docs/profile-agb-hle.md`, `AGENTS.md`.
- Phase 51 records: `51-01-SUMMARY.md`, `51-02-SUMMARY.md`, `51-03-SUMMARY.md`,
  `51-04-SUMMARY.md`, `51-RESEARCH.md`, `51-VERIFICATION.md`.
- `.planning/research/v15.0-first-visible-session/SUMMARY.md` (authoritative
  IntrWait/Halt contract, including the "Corollary conflict" resolution).
- `.planning/research/v15.0-first-visible-session/FEATURES.md:176-276`
  (IntrWait/VBlankIntrWait/Halt semantics and source labels).
- `.planning/REQUIREMENTS.md` (HLE-18/19/20), `.planning/STATE.md`.

### Secondary (MEDIUM confidence)
- GBATEK — BIOS Halt Functions, BIOS Functions, GBA Interrupt Control:
  <https://problemkaputt.de/gbatek.htm> (cited through FEATURES.md).
- GBA BIOS Reference — SWI 0x02, 0x04, 0x05 and the `0x358` flag-word helper:
  <https://retrointernals.github.io/gba-bios-reference/> (cited through
  FEATURES.md).
- Nintendo AGB Programming Manual v1.1 (third-party-hosted copy; cited, not
  reproduced): <https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf>.

### Tertiary (LOW confidence — comparison only, never implementation source)
- mGBA HLE BIOS stub (MPL-2.0), VBA-M (GPL-2.0), emibios (LGPL-3.0) — behavioral
  comparison only; no code copied.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — the toolchain is present and no new dependency is
  needed; the phase is pure C17/CMake/CTest work.
- Architecture: HIGH — every code path and test seam was read directly this
  session; the wait-state and completion-check design is MEDIUM because it is
  project-selected, not hardware-qualified.
- Pitfalls: HIGH — the ordering, preview-match, and busy-loop pitfalls are
  grounded in the read run-loop code; the semantic pitfalls are MEDIUM because
  the service identity is secondary-source-qualified.

**Research date:** 2026-12-10
**Valid until:** 2027-01-09 (30 days; stable repository and toolchain)
