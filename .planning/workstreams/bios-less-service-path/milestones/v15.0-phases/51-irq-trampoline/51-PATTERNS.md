# Phase 51: IRQ Trampoline - Pattern Map

**Mapped:** 2026-12-10
**Files analyzed:** 13 (plus 2 conditional)
**Analogs found:** 13 / 13 (one sub-pattern, the top-of-loop sentinel gate, has only a partial analog)

All analog paths below were verified with `git ls-files` and are tracked source.
No `.gsd/capabilities/` mirror paths appear in this map.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/cpu.c` (new unit kinds, planners, sentinel gate, stop reasons) | core machine / unit planner | event-driven + async machine action with bus memory effects | `src/cpu.c` existing `GBL_CPU_UNIT_EXCEPTION` + `GBL_CPU_UNIT_HLE_SWI` paths | exact (same file, same pipeline) |
| `include/gamebloke/gamebloke.h` (stop reasons, `irq_trampoline_active`) | model / type definitions | n/a (declarations) | existing stop-reason enum, CPU state struct, HLE mask block | exact |
| `src/hle_services.h` (`irq` planner tag `none` -> `irq`) | config / closed registry | n/a (macro table) | existing six-row `GBL_HLE_SERVICE_TABLE` | exact |
| `runner/run.c` (stop-name mapping) | adapter / result mapper | request-response (result serialization) | existing `no-bios-irq` / `hle-cpuset-guard` cases | exact |
| `tests/cpu_test.c` (new `hle.irq` group) | test | unit + event-driven assertions | `test_hle_arm_dispatch`, `test_irq_boundary_contract`, `test_hle_mask_zero_no_bios_control` | exact |
| `tests/state_check.h` (`gbl_test_cpu_equal`, direct-start) | test utility | transform (state comparison) | existing field-by-field comparison | exact |
| `tests/core.cmake` (register selector) | build config | n/a | existing `foreach(selector IN ITEMS ...)` list | exact |
| `tests/inventory/ci.txt` (CI row) | config / inventory | n/a | existing `cpu.hle` row | exact |
| `tests/runner_test.c` (stop-reason table, conditional) | test | table-driven | existing stop-reason row list | exact |
| `tests/gates/test_hle_parity.py` (planner expectation + negative control) | gate (Python unittest) | transform / validation | existing planner + mask-bit checks | exact |
| `contracts/hle-services.json` (`irq.return` text) | contract data | n/a | existing `irq` row | exact |
| `contracts/hle-evidence.json` (new check ID) | contract data | n/a | existing `checks` list | exact |
| `docs/profile-agb-hle.md` (prose: irq implemented) | documentation | n/a | existing "BIOS provider" section | exact |
| `tests/fixtures/instruction_image.c` + `CMakeLists.txt` (conditional) | test fixture | file-I/O (generated ROM) | existing `owned-hle-cpuset.gba` generator | exact, only if runner-level test is added |
| `profiles/agb-hle.json` (conditional) | profile data | n/a | `bios_boot_state` / `irq_input_power_policy` | role-match, only if a new pinned field is chosen |

## Pattern Assignments

### `src/cpu.c` (core machine, event-driven async unit)

**Analog:** existing `GBL_CPU_UNIT_EXCEPTION` + `GBL_CPU_UNIT_HLE_SWI` in the same file.

**Unit-kind enum** (`src/cpu.c:84-97`) — append two kinds, do not overload the exception kind:

```c
typedef enum gbl_cpu_unit_kind {
    ...
    GBL_CPU_UNIT_EXCEPTION,
    GBL_CPU_UNIT_HLE_SWI,
    GBL_CPU_UNIT_HLE_STOP
} gbl_cpu_unit_kind;
```

**Unit struct fields already available** (`src/cpu.c:151-191`) — reuse, do not add a second effect engine:

```c
    bool changes_state;
    bool thumb_state;
    bool asynchronous;
    ...
    gbl_cpu_stop_reason hle_stop_reason;
    uint64_t hle_internal_cycles;
    uint32_t fetch_address[GBL_CPU_FETCH_SLOT_MAX];
    gbl_bus_access_class fetch_class[GBL_CPU_FETCH_SLOT_MAX];
    gbl_cpu_data_slot data_slots[GBL_CPU_DATA_SLOT_MAX];
    uint32_t results[GBL_CPU_RESULT_SLOT_MAX];
    gbl_cpu_register_effect register_effects[GBL_CPU_REGISTER_EFFECT_MAX];
    gbl_cpu_status_effect status_effects[GBL_CPU_STATUS_EFFECT_MAX];
```

Hard capacity constraints that shape the design (`src/cpu.c:193-204`):

```c
_Static_assert(GBL_CPU_FETCH_SLOT_MAX == 2u &&
                   GBL_CPU_STATUS_EFFECT_MAX == 1u,
               "maximum block work retains two refill slots and one status effect");
```

Consequence: the entry cannot use two status effects (`SPSR_irq <- CPSR` plus `CPSR <- IRQ|I`). Follow `gbl_cpu_enter_exception`'s imperative commit instead.

**Effect-scheduling helpers to call** (`src/cpu.c:358-488`):
- `gbl_cpu_add_data_write_slot(unit, address, width, value)` — returns bool; assigns `GBL_BUS_CLASS_NONSEQUENTIAL`.
- `gbl_cpu_add_data_read_slot(unit, address, width, alignment_lane, rotate_word_read, &result_index)` — increments `result_count` and assigns sequential result indices in call order.
- `gbl_cpu_add_literal_register_effect(unit, reg, bank_cpsr, value)` / `gbl_cpu_add_result_register_effect(unit, reg, bank_cpsr, result_index)`.
- `gbl_cpu_add_status_effect(unit, mask, value)` (CPSR) and `gbl_cpu_add_spsr_status_effect(unit, spsr_index, mask, value)`.

**Exception-entry imperative sequence to reproduce minus the stop** (`src/cpu.c:797-820`):

```c
    cpu = &machine->cpu;
    saved_cpsr = cpu->cpsr;
    cpu->spsr[plan.spsr_index] = plan.reset_policy ? 0u : saved_cpsr;
    next_cpsr = saved_cpsr & ~(GBL_CPU_CPSR_T | GBL_CPU_CPSR_MODE_MASK);
    next_cpsr |= plan.mode | GBL_CPU_CPSR_I;
    ...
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

**HLE difference (binding):** do not set `execution_address = 24`, do not set `stopped`, do not set `stop_reason`. Set `execution_address = handler`, refill at the handler, set `irq_trampoline_active = true`.

**IRQ return address** (`src/cpu.c:668-676`) — the frame's LR value:

```c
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

**Refill helpers** (`src/cpu.c:835-854`, `934-948`) — use `gbl_cpu_schedule_refill` for the 8-byte handler refill (two words, nonsequential + sequential). `gbl_cpu_fetch_address_valid` rejects unaligned/wrapping addresses.

**Banked register access** (`src/cpu.c:998-1088`) — `gbl_cpu_read_register_in_bank` / `gbl_cpu_write_register_in_bank` take an explicit `bank_cpsr`; `gbl_cpu_commit_effects` (`1090-1115`) applies register effects through them.

**HLE planner pattern** (`src/cpu.c:2522-2695`) — the exact shape to extend:

```c
typedef enum gbl_hle_planner {
    GBL_HLE_PLANNER_NONE = 0,
    GBL_HLE_PLANNER_CPUSET = 1
} gbl_hle_planner;

#define GBL_HLE_PLANNER_none GBL_HLE_PLANNER_NONE
#define GBL_HLE_PLANNER_cpuset GBL_HLE_PLANNER_CPUSET
```

`gbl_cpu_hle_service_mask` and `gbl_cpu_hle_service_planner` both skip rows whose `swi` is `GBL_HLE_NO_SWI` (`2537-2565`). The `irq` row is therefore not reachable through the SWI dispatch switch (`2657-2695`) — it needs a dedicated planner invoked from the boundary sampler, not a new `case` in `gbl_cpu_dispatch_swi`.

**Boundary sampler to branch from** (`src/cpu.c:5414-5453`):

```c
            boundary_irq.accepted = boundary_irq.eligible &&
                                    boundary_irq.master_enabled &&
                                    !boundary_irq.cpu_masked;
            if (boundary_irq.accepted) {
                if (!gbl_cpu_schedule_exception(&unit, GBL_EXCEPTION_IRQ)) {
                    run_result.termination = GBL_RUN_STOPPED;
                    run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                    break;
                }
                unit.asynchronous = true;
                unit.instruction_address =
                    boundary_irq.next_instruction_address;
                unit.thumb_state =
                    (machine->cpu.cpsr & GBL_CPU_CPSR_T) != 0u;
                asynchronous_irq = true;
            }
```

HLE branch shape: `if (boundary_irq.accepted && (machine->hle_service_mask & GBL_HLE_SERVICE_IRQ) != 0u) { ... new planner ... } else { <original block unchanged> }`. Mask 0 must take the original path byte-for-byte.

**Top-of-loop sentinel gate** — partial analog only. The closest existing top-of-loop gates are the `machine->cpu.stopped` check (`src/cpu.c:5190-5202`) and the pipeline-valid boundary check (`5414`). Place the sentinel check before the DMA/HALT/boundary blocks, gated on `machine->cpu.irq_trampoline_active`, comparing `machine->cpu.execution_address` with the sentinel and `sentinel - 4`. Build a `GBL_CPU_UNIT_HLE_IRQ_RETURN` unit and set a local `asynchronous_irq = true` so decode is skipped.

**Run-loop integration points that must be honored:**
- Async units never emit an instruction record (`src/cpu.c:5537-5550`: `if (unit.kind != GBL_CPU_UNIT_REFILL && !unit.asynchronous)`).
- `unit.internal_cycles` is charged exactly once at `5636-5648`; `unit.hle_internal_cycles` at `5652-5664`. Set one, never both, for the same cost.
- Data slots execute at `5665-5723` through `gbl_bus_read` / `gbl_bus_write` with a `GBL_TRACE_BUS` record each.
- Advance/retire (`5771-5803`): the `else` branch at `5796-5803` increments `retired_instructions` and `run_result.instructions`. A new async kind must branch to a dedicated path (like `GBL_CPU_UNIT_BRANCH` does at `5782-5795`) and must not reach either increment.
- Observation publish at `5818-5820` copies `boundary_irq` into `machine->cpu.irq_observation` after every unit.

**Stop-result mapping** (`src/cpu.c:4276-4305`) — every new `GBL_CPU_STOP_HLE_IRQ_*` value must be added to the `GBL_RUN_REASON_GUEST_STOP` case group, otherwise it defaults to `GBL_RUN_REASON_BUS_ERROR`.

---

### `include/gamebloke/gamebloke.h` (model, declarations)

**Analog:** existing stop-reason enum and CPU state struct.

**Stop reasons** (`include/gamebloke/gamebloke.h:598-619`) — append after value 19, keep numbering append-only:

```c
typedef enum gbl_cpu_stop_reason {
    ...
    GBL_CPU_STOP_UNSUPPORTED_HLE_SWI = 17,
    GBL_CPU_STOP_HLE_CPUSET_GUARD = 18,
    GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED = 19
} gbl_cpu_stop_reason;
```

**HLE mask and boot constants** (`621-648`) — reuse `GBL_HLE_SERVICE_IRQ` (bit 5) and `GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS` (`0x03007FFC`); do not add a second pointer constant. Add the sentinel as a new `GBL_HLE_IRQ_*` constant near this block (Claude's discretion) so the parity/evidence gates can pin it if desired.

**IRQ observation** (`701-721`) — do not widen unless a runner-level result is added. Note the open question: setting `last_exception = irq` for the HLE path makes `cmake/CheckResult.cmake:2379-2383` demand a `no-bios-irq` stop.

**CPU state** (`730-751`) — add one field:

```c
typedef struct gbl_cpu_state {
    ...
    gbl_cpu_irq_observation irq_observation;
} gbl_cpu_state;
```
-> add `bool irq_trampoline_active;` (after `irq_observation` is the natural place; no padding concern in this struct today).

**Bus region authority** (`455-466`, declaration `521`) — `gbl_bus_region_for_address` is the only classifier the pointer guard may use.

---

### `src/hle_services.h` (closed registry)

**Analog:** the existing table (`src/hle_services.h:17-23`):

```c
#define GBL_HLE_SERVICE_TABLE(X) \
    X(cpuset, swi, 11u, GBL_HLE_SERVICE_CPUSET, cpuset) \
    ...
    X(irq, irq, GBL_HLE_NO_SWI, GBL_HLE_SERVICE_IRQ, none)
```

Change only the last field of the `irq` row from `none` to `irq`, and update the header comment at lines 14-16 ("`none` for a registered-but-unimplemented service"). The parity gate reads this table literally.

---

### `runner/run.c` (adapter)

**Analog:** existing stop-name switch (`runner/run.c:1975-2005`):

```c
        case GBL_CPU_STOP_IRQ_NO_BIOS: name = "no-bios-irq"; break;
        ...
        case GBL_CPU_STOP_HLE_CPUSET_GUARD:
            name = "hle-cpuset-guard";
            break;
        case GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED:
            name = "hle-service-not-implemented";
            break;
```

Add one `case` per new stop reason with a distinct hyphenated name (e.g. `hle-irq-handler-zero`, `hle-irq-handler-unmapped`, `hle-irq-handler-unaligned`, `hle-irq-stack-invalid`, `hle-irq-nested`). No other runner change is needed for a unit-only phase.

---

### `tests/cpu_test.c` (test group `hle.irq`)

**Analogs:** three existing test shapes.

**Assertion/count helpers** (`tests/cpu_test.c:229-265`) — every run must use `run_units` (or `run_traced_units`) so `run_result_components_match` proves `cycles == bus + internal + wait`:

```c
static bool run_units(gbl_machine *machine, uint64_t cycles, uint64_t units,
                      gbl_run_result *result)
{
    const gbl_run_options options = {
        .cycle_budget = cycles,
        .unit_limit = units,
        .category_mask = 0u,
        .trace_buffer = NULL
    };
    ...
}
```

**IRQ boundary fixture** (`tests/cpu_test.c:14519-14555`) — `prepare_irq_boundary_machine(machine, thumb)` loads an empty image and seeds a valid two-entry pipeline. Reuse it for the mask-0 control and for the mask-set entry test.

**Mask-0 control assertion shape** (`tests/cpu_test.c:14688-14723`) — the exact fields the unchanged path must still produce:

```c
    test_case(ready && result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.instructions == 0u && result.internal_cycles == 1u &&
                  machine.cpu.retired_instructions == 1u &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_IRQ &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_IRQ_NO_BIOS &&
                  machine.cpu.irq_observation.accepted &&
                  machine.cpu.irq_observation.entered && ...
```

**HLE dispatch test shape** (`tests/cpu_test.c:18067-18118`) — `machine_load`, `prepare_arm_instruction`, `gbl_machine_set_hle_services`, then `run_units` with an exact instruction/cycle assertion and a no-effect assertion. Copy this structure for the trampoline entry/epilogue tests.

**Named-stop negative shape** (`tests/cpu_test.c:18120-18154`) — asserts `result.cycles == 0u`, `result.instructions == 0u`, exact `stop_reason`, and "writes no memory". Use for the pointer-class table and the nested refusal.

**Mask-0 control** (`tests/cpu_test.c:18274`) — `test_hle_mask_zero_no_bios_control` is the existing precedent for "mask 0 keeps the no-BIOS path"; add an IRQ-specific sibling.

**Selector registry** (`tests/cpu_test.c:19359-19461`):

```c
static const cpu_test_function hle_functions[] = { ... };
...
static const cpu_test_group cpu_test_groups[] = {
    ...
    CPU_TEST_GROUP("hle", 95u, hle_functions),
    CPU_TEST_GROUP("boot_state", 17u, hle_boot_state_functions),
    ...
};
```

Add `hle_irq_functions[]` and `CPU_TEST_GROUP("hle.irq", N, hle_irq_functions)`; the assertion count must equal the number of `test_case` calls.

---

### `tests/state_check.h` (test utility)

**Analog:** `gbl_test_cpu_equal` (`tests/state_check.h:449-521`) and `gbl_test_cpu_is_direct_start` (`523-...`).

Both compare fields explicitly. Add `left->irq_trampoline_active != right->irq_trampoline_active` to the equal check, and `cpu->irq_trampoline_active` (must be false) to the direct-start check. Omitting either makes a state-diff test pass silently.

---

### `tests/core.cmake` (build config)

**Analog:** the selector list at `tests/core.cmake:434-440`:

```cmake
foreach(selector IN ITEMS arithmetic ... unit_boundaries irq.boundary irq.refusal power.boundary hle boot_state)
  gbl_add_test(
    NAME cpu.${selector}
    LABELS cpu core unit
    COMMAND $<TARGET_FILE:cpu_test> ${selector})
endforeach()
```

Add `hle.irq` to this list (it becomes CTest name `cpu.hle.irq`). Do not add a separate `gbl_add_test` block.

---

### `tests/inventory/ci.txt` (inventory)

**Analog:** `tests/inventory/ci.txt:126-129`:

```text
cpu.hle core,cpu,unit
cpu.hle.determinism core,cpu,unit
cpu.irq.boundary core,cpu,unit
cpu.irq.refusal core,cpu,unit
```

Add `cpu.hle.irq core,cpu,unit` in sorted position. The evidence gate reconciles the manifest `checks` list against this file in both directions.

---

### `tests/runner_test.c` (conditional test)

**Analog:** stop-reason table (`tests/runner_test.c:163-176`):

```c
        { GBL_EXCEPTION_IRQ, GBL_CPU_STOP_IRQ_NO_BIOS, "no-bios-irq", false },
        ...
          "hle-service-not-implemented", true },
        ...
          "hle-cpuset-guard", true }
```

Add one row per new stop reason only if the runner maps them (it will, per `runner/run.c`). The third field is the exact string the runner emits.

---

### `tests/gates/test_hle_parity.py` (gate)

**Analog:** the planner expectation at `tests/gates/test_hle_parity.py:59-70` and `207-214`:

```python
MASK_BITS = {
    "cpuset": 0,
    ...
    "irq": 5,
}
...
        expected_planner = (CPUSET_PLANNER if name == "cpuset"
                            else NONE_PLANNER)
        if planner != expected_planner:
            findings.append(
                "table: %s planner tag is %r, expected %r"
                % (name, planner, expected_planner))
```

Replace the two-value ternary with an explicit mapping (`cpuset` -> `cpuset`, `irq` -> `irq`, everything else -> `none`). Add a negative control modeled on `test_wrong_planner_fails` (`431-436`) that mutates the `irq` planner tag back to `none` and asserts the finding text.

The existing `irq`-specific controls (`test_irq_mask_bit_fails` at `412-416`, `test_irq_row_with_swi_fails` at `418-423`, `test_irq_kind_drift_fails` at `425-429`) must keep passing unchanged.

---

### `contracts/hle-services.json` (contract data)

**Analog:** the `irq` row (`contracts/hle-services.json:90-102`):

```json
    {
      "name": "irq",
      "kind": "irq",
      ...
      "handler_pointer": "0x03007FFC",
      "zero_handler_policy": "no-handler-installed-named-stop; never jump to 0x0",
      "return": "registered in Phase 50 but not implemented; a zero handler pointer is a named stop and the trampoline never jumps to 0x0",
      "evidence_ceiling": "project-selected trampoline contract; secondary-source-qualified dispatcher identity; no Nintendo BIOS equivalence"
    }
```

Replace `return` with the implemented behavior (frame shape, sentinel return, four return forms, pointer classes, nested refusal) and keep the evidence ceiling wording. `hle.lint` (`cmake/CheckHleServices.cmake`) validates schema/kind/encoding/ceiling, so keep the `kind: "irq"` shape and the negation phrasing.

---

### `contracts/hle-evidence.json` (contract data)

**Analog:** `contracts/hle-evidence.json:19-28`:

```json
  "checks": [
    "cpu.hle",
    ...
    "gates.hle.parity.unit",
    ...
  ]
```

Add the new check ID (e.g. `cpu.hle.irq`) in sorted position. `tests/gates/test_hle_evidence.py` rejects an ID missing from `tests/inventory/ci.txt` and an unknown ID, and it pins `agb_hle_profile.bios_provider` — no change to that string is needed.

---

### `docs/profile-agb-hle.md` (documentation)

**Analog:** "BIOS provider" section (`docs/profile-agb-hle.md:43-56`):

```markdown
This profile declares `hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`
as its BIOS provider, ...
ARM and Thumb SWI dispatch and `hle:cpuset` copy/fill are implemented
under the opt-in `agb-hle` profile; the remaining names are registered with the
`swi` or `irq` kind their registry entries record.
```

Update the "implemented" sentence to name the IRQ trampoline and state explicitly what it does not do (no `IF` ack, no flag-word write, no `IME`/`IE` change, no default handler). Keep the "project-selected / secondary-source-qualified / no Nintendo BIOS equivalence" framing. If the sentinel is recorded in the phase record only (per CONTEXT), do not add a profile field.

---

### Conditional: `tests/fixtures/instruction_image.c` + `CMakeLists.txt`

Only if the planner adds a runner-level synthetic IRQ ROM. **Analog:** the existing owned generator that produces `generated/fixtures/owned-hle-cpuset.gba` (`contracts/hle-evidence.json:4-7`). Keep the fixture synthetic and owned; no BIOS bytes.

### Conditional: `profiles/agb-hle.json`

Only if a new pinned value is chosen. **Analog:** `bios_boot_state` and `irq_input_power_policy` (`profiles/agb-hle.json:304, 360-361`). The existing `exception_entry_cycles: 1` and `entry_internal_cycles: 1` already match the recommended entry cost; the parity gate pins only `GBL_HLE_BOOT_*`, so a new profile field requires a matching `BOOT_FIELDS`/`BOOT_ZERO_FIELDS` addition in `test_hle_parity.py`.

## Shared Patterns

### HLE mask gating (mask 0 byte-identical)
**Source:** `src/cpu.c:2663-2666`, `src/hle_services.h:17-23`
**Apply to:** every new branch in `src/cpu.c`.

```c
    if (machine->hle_service_mask == 0u) {
        return gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI);
    }
```

For the IRQ path the equivalent guard is `(machine->hle_service_mask & GBL_HLE_SERVICE_IRQ) != 0u` around the new planner only; the sentinel check is additionally gated on `machine->cpu.irq_trampoline_active`.

### Plan at decode, execute at commit
**Source:** `src/cpu.c:2567-2651` (CpuSet planner) and `src/cpu.c:358-488` (slot helpers)
**Apply to:** both new unit kinds. All addresses, register values, guard decisions, and cycle costs are decided before any memory effect; data slots are executed by the generic loop; register/status effects are applied by `gbl_cpu_commit_effects` (`1090-1115`). A preflight refusal therefore writes nothing.

### Named terminal stops
**Source:** `src/cpu.c:2616-2619`, `2683-2693`; `runner/run.c:1975-2005`
**Apply to:** zero/BIOS/I-O/unaligned/unmapped handler pointers, invalid IRQ stack span, nested entry.

```c
            unit->kind = GBL_CPU_UNIT_HLE_STOP;
            unit->hle_stop_reason = GBL_CPU_STOP_HLE_CPUSET_GUARD;
```

The `HLE_STOP` unit is handled before the time builder at `src/cpu.c:5464-5486`, so a planned stop costs zero cycles and writes nothing. Each new reason needs an enum value, a `gbl_cpu_stop_result` case, and a `runner/run.c` name.

### Time accounting through the canonical authority
**Source:** `src/cpu.c:5636-5664`, `tests/cpu_test.c:229-248`
**Apply to:** entry cost and every frame read/write. Put the entry cost in `unit.internal_cycles` (charged at `5636-5648`); the six frame writes/reads are data slots and are quoted by the time builder. Never call `gbl_bus_internal` manually for the same cost. `run_result_components_match` will fail the test on drift.

### Asynchronous units never retire
**Source:** `src/cpu.c:5537-5550`, `5771-5803`
**Apply to:** `GBL_CPU_UNIT_HLE_IRQ` and `GBL_CPU_UNIT_HLE_IRQ_RETURN`. Set `unit.asynchronous = true`; give the epilogue its own advance branch that sets `execution_address`, clears the pipeline, and does not increment `retired_instructions` or `run_result.instructions`.

### One status effect per unit
**Source:** `src/cpu.c:52`, `193-204`
**Apply to:** the entry. `GBL_CPU_STATUS_EFFECT_MAX == 1u`, so the mode switch (`SPSR_irq <- CPSR`, `CPSR <- IRQ|I|T0`) must be committed imperatively in a dedicated execute step, as `gbl_cpu_enter_exception` does at `797-805`. The epilogue's single `CPSR <- SPSR_irq` fits in one status effect.

### Bus region classification
**Source:** `include/gamebloke/gamebloke.h:521`, `src/bus.c:77-105`
**Apply to:** the handler-pointer guard. `gbl_bus_region_for_address` classifies `0x00000000-0x00003FFF` as BIOS, `0x02000000-0x02FFFFFF` EWRAM, `0x03000000-0x03FFFFFF` IWRAM, `0x08000000-0x0DFFFFFF` ROM; everything else is `UNMAPPED`. Accept only EWRAM/IWRAM/ROM for both words of the 8-byte refill span.

### Canonical verification lane
**Source:** `AGENTS.md:106-129`
**Apply to:** every task commit. Per-task: `build/ci/cpu_test hle.irq` (and `build/ci/cpu_test irq.boundary` for the mask-0 control). Per-wave: `cmake --workflow --preset ci`. Each new gate needs a negative control; skipped/missing checks must be visible.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| (sub-pattern) top-of-loop sentinel gate in `src/cpu.c` | core machine | event-driven | No existing code compares `execution_address` to a reserved trap address. Closest gates are `machine->cpu.stopped` (`5190-5202`) and the pipeline-valid boundary check (`5414`); model the new gate on those, and gate it on `irq_trampoline_active` so mask-0 and non-trampoline runs are unaffected. |

Everything else has a direct analog listed above.

## Metadata

**Analog search scope:** `src/`, `include/gamebloke/`, `runner/`, `tests/`, `contracts/`, `profiles/`, `docs/`, `cmake/`
**Files scanned:** 16 tracked source/contract/test files (read directly, targeted ranges for `src/cpu.c` and `tests/cpu_test.c`)
**Pattern extraction date:** 2026-12-10
**Tracked-source check:** all named analog paths return non-empty from `git ls-files`; no capability-mirror paths used.
