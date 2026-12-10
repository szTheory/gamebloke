# Phase 46: HLE Dispatch and CpuSet - Pattern Map

**Mapped:** 2026-12-09
**Files analyzed:** 15 (5 new, 10 modified)
**Analogs found:** 15 / 15 (all have a close in-tree analog; two new-file analogs are partial)

## Locked decisions carried into this map

- Setter seam: `gbl_machine_set_hle_services(gbl_machine *, uint32_t mask)`, mirrors `gbl_machine_set_power_state`; core stays profile-agnostic; unknown mask bits refused; mask 0 restores the no-BIOS path.
- Two new stops: `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI`, `GBL_CPU_STOP_HLE_CPUSET_GUARD`; no-BIOS keeps `GBL_CPU_STOP_SWI_NO_BIOS` at the same PC/cycle.
- Hardware-audited effects only: r3 = `0x170`, r2/flags preserved, r0/r1 advanced on 32-bit copy and unchanged on 16-bit copy; labelled `secondary-source-qualified`.
- Count 0 is a continuing no-op (Z set, no writes, no terminal stop); the guard is the terminal stop with no writes.
- Project-selected deterministic cycle policy (fixed dispatch + per-unit); documented and labelled project-selected.
- Hand-maintained C table in the core + CMake/Python parity gate against `contracts/hle-services.json`.
- No BIOS vector fetch, no SVC mode/SPSR/bank change.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `include/gamebloke/gamebloke.h` (modify) | public API / enum / struct | request-response | same file: stop enum `598-616`, struct `840-884`, power seam `1005-1008` | exact |
| `src/machine.c` (modify) | service setter / state reset | request-response | `gbl_machine_set_power_state` `5943-5954`; `gbl_machine_clear_mutable_state` `5772-5863` | exact |
| `src/hle.c` (new) | service handler / registry | transform + file-I/O-free | `src/machine.c` setter shape + `src/bus.c` helpers | role-match (no dedicated HLE file exists) |
| `src/hle_services.h` (new) | config / closed registry | transform | `cmake/CheckHleServices.cmake:44-49` pinned set; `src/cpu_helpers.h` internal-header style | partial (no X-macro table exists) |
| `src/cpu.c` (modify) | controller (decode/dispatch/execute) | request-response + transform | `gbl_cpu_schedule_sequential_fetch` `892-906`, `gbl_cpu_schedule_exception` `1707-1714`, unit effect model `389-446`, run loop `5130-5448` | exact |
| `runner/run.c` (modify) | adapter / classifier | request-response | provider grammar `390-429`, profile reader `997-1060`, `gbl_runner_classify_guest_stop` `1842-1894`, machine init `2218-2242` | exact |
| `tests/cpu_test.c` (modify) | test | in-process unit matrix | group harness `17810-17822`/`18176-18238`, no-BIOS control `823-892` | exact |
| `tests/runner_test.c` (modify) | test | in-process matrix + JSON | `gbl_test_guest_stop_json_matrix` `145-231`, instruction stop rows `236-251` | exact |
| `tests/core.cmake` (modify) | build/test config | config | selector loop `404-434` | exact |
| `tests/gates.cmake` (modify) | test config | config | HLE registry gate block `241-265` | exact |
| `tests/ci_gates.cmake` (modify) | CI routing config | config | Python gate registration `37-45` | exact |
| `tests/gates/test_hle_parity.py` (new) | test / gate | transform (parse C list + JSON) | `tests/gates/test_phase45_records.py` + `tests/gates/phase45_records.py` | role-match |
| `tests/gates/hle_determinism.cmake` (new) | gate | fresh-process batch | `tests/gates/determinism_case.cmake:300-361` | role-match |
| `tests/inventory/{ci,asan,hygiene}.txt` (modify) | inventory config | config | sorted `<name> <labels>` rows, e.g. `tests/inventory/hygiene.txt:44-58` | exact |
| `docs/profile-agb-hle.md` / `docs/evidence-contract.md` (modify) | docs | n/a | current stale sentences (Pitfall 13) | n/a |

---

## Pattern Assignments

### `include/gamebloke/gamebloke.h` (public API, request-response)

**Analog:** itself — append to the existing enum, struct, and seam block.

**Stop enum append** (`include/gamebloke/gamebloke.h:598-616`) — append after `GBL_CPU_STOP_HALT_DEADLOCK = 16`; do not renumber:

```c
typedef enum gbl_cpu_stop_reason {
    ...
    GBL_CPU_STOP_STOP_REQUESTED = 15,
    GBL_CPU_STOP_HALT_DEADLOCK = 16,
    GBL_CPU_STOP_UNSUPPORTED_HLE_SWI = 17,   /* new */
    GBL_CPU_STOP_HLE_CPUSET_GUARD = 18       /* new */
} gbl_cpu_stop_reason;
```

**Mask macros** — place beside the stop enum or near the machine seam. Bit 0 is `cpuset` (Assumption A6); `MASK_ALL` covers defined services only:

```c
#define GBL_HLE_SERVICE_CPUSET UINT32_C(1u << 0)
#define GBL_HLE_SERVICE_MASK_ALL GBL_HLE_SERVICE_CPUSET
```

**Machine struct field** (`include/gamebloke/gamebloke.h:840-884`; add next to `power_state` at line 843). The public interface is the setter, not the field:

```c
typedef struct gbl_machine {
    uint64_t master_cycles;
    uint64_t next_event_sequence;
    gbl_machine_power_state power_state;
    uint32_t hle_service_mask;   /* new: 0 = no-BIOS path */
    uint32_t open_bus;
    ...
} gbl_machine;
```

**Setter declaration** — mirror `gbl_machine_set_power_state` (`1005-1008`) directly after it:

```c
/* Internal HLE activation seam. Validates the mask, refuses unknown bits
 * without mutation, and leaves the canonical machine profile-agnostic. */
gbl_time_status gbl_machine_set_hle_services(
    gbl_machine *machine, uint32_t service_mask);
```

**Reused APIs in the handler:** `gbl_bus_project_read` `928-933`, `gbl_bus_project_vram_lane` `937-940`, `gbl_mailbox_read` `1072`, `gbl_bus_write` `1112`.

---

### `src/machine.c` (setter, request-response)

**Analog:** `gbl_machine_set_power_state` (`src/machine.c:5943-5954`).

**Core setter pattern** — copy the validate-then-mutate shape; refuse unknown bits without mutation:

```c
gbl_time_status gbl_machine_set_power_state(
    gbl_machine *machine, gbl_machine_power_state state)
{
    if (machine == NULL || !machine->initialized ||
        (state != GBL_MACHINE_POWER_RUNNING &&
         state != GBL_MACHINE_POWER_HALTED &&
         state != GBL_MACHINE_POWER_STOPPED)) {
        return GBL_TIME_STATUS_INVALID_ARGUMENT;
    }
    machine->power_state = state;
    return GBL_TIME_STATUS_OK;
}
```

Implement `gbl_machine_set_hle_services` next to it; reject `(mask & ~GBL_HLE_SERVICE_MASK_ALL) != 0` and return `GBL_TIME_STATUS_INVALID_ARGUMENT` before assigning `machine->hle_service_mask = mask`.

**Reset semantics** (`src/machine.c:5772-5863`) — add `machine->hle_service_mask = 0u;` beside `machine->power_state = GBL_MACHINE_POWER_RUNNING;` (line 5778). This makes `gbl_machine_reset`/`gbl_machine_init` clear HLE (Assumption A7). `gbl_machine_init` (`5879-5905`) already funnels through `gbl_machine_clear_mutable_state`.

---

### `src/hle.c` (new service handler, transform)

**Analog:** the setter shape above plus the effect/memory helpers in `src/cpu.c` and `src/bus.c`. There is no existing HLE file, so this is a role-match: keep the file a thin, pure planner/executor called from `src/cpu.c`.

**Do not hand-roll** (per RESEARCH "Don't Hand-Roll"):

- Source reads: `gbl_bus_project_read` (`src/bus.c:758-809`) — non-mutating, region-accurate, ROM-tail/open-bus.
- Video destination bytes: `gbl_bus_project_vram_lane` (`include/gamebloke/gamebloke.h:937-940`).
- Register/flag commit: `gbl_cpu_add_literal_register_effect` (`src/cpu.c:389-410`) + `gbl_cpu_add_status_effect` (`src/cpu.c:435-446`), committed by `gbl_cpu_commit_effects` (`src/cpu.c:1048-1073`).
- Time charge: `gbl_bus_internal` (`src/bus.c:1194-1217`).
- Memory write lane semantics: `gbl_bus_write_lane` (`src/bus.c:811-893`) — EWRAM/IWRAM direct, PRAM/VRAM/OAM lane-projected, ROM read-only outcome, IO/unmapped outcome. Do not re-implement the region switch.

**Suggested split:** `src/hle.c` exposes a plan function that fills the unit effects and a small `uint64_t` HLE internal-cycle field; `src/cpu.c` owns the unit kind, scheduling, preflight, and run-loop charge. If the planner keeps everything in `src/cpu.c`, `src/hle.c` is optional; the pattern is identical.

---

### `src/hle_services.h` (new closed registry, transform)

**Analog:** the pinned authority set in `cmake/CheckHleServices.cmake:44-49` and the internal-header convention in `src/cpu_helpers.h:1-8` / `src/dma_internal.h:1-3`.

**Header guard/import pattern** (from `src/dma_internal.h:1-3`):

```c
#ifndef GBL_HLE_SERVICES_H
#define GBL_HLE_SERVICES_H

#include "gamebloke/gamebloke.h"
```

**Table pattern** — a hand-maintained X-macro list so the parity gate can parse it. Match the contract exactly (`contracts/hle-services.json:5-11`): `cpuset`, SWI 11, thumb `DF0B`, ARM `EF0B0000`, mask bit 0.

```c
/* X(name, swi, mask). contracts/hle-services.json is the authority; the
 * tests/gates/test_hle_parity.py gate compares this list to the contract. */
#define GBL_HLE_SERVICE_TABLE(X) \
    X(cpuset, 11u, GBL_HLE_SERVICE_CPUSET)
```

Do not generate this from JSON at build time (locked decision: hand-maintained table + gate). Include it from `src/cpu.c`.

---

### `src/cpu.c` (controller, request-response + transform)

**Analog:** itself. This is the highest-risk file; reuse the existing unit model rather than adding a parallel execution path.

**Unit kind enum** (`src/cpu.c:62-73`) — append, do not reorder:

```c
typedef enum gbl_cpu_unit_kind {
    ...
    GBL_CPU_UNIT_UNDEFINED,
    GBL_CPU_UNIT_EXCEPTION,
    GBL_CPU_UNIT_HLE_SWI,    /* registered service, normal sequential unit */
    GBL_CPU_UNIT_HLE_STOP    /* terminal HLE stop */
} gbl_cpu_unit_kind;
```

**Unit struct** (`src/cpu.c:116-153`) — add a `uint64_t` HLE internal-cycle field (separate from the `uint8_t internal_cycles` bookkeeping mirror) and a small plan struct for count/width/fill/source/destination/guard. Add new kinds to the terminal check at `5120-5133`.

**Decode dispatch** — replace both direct SWI schedulers with one helper. Thumb site `src/cpu.c:2500-2502`:

```c
if ((opcode & UINT16_C(0xFF00)) == UINT16_C(0xDF00)) {
    return gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI); /* replace */
}
```

ARM site `src/cpu.c:3196-3206` (condition check at `3197-3204` must stay; ARM service = `(opcode >> 16) & 0xFF`, not `& 0xFF`):

```c
if ((opcode & UINT32_C(0x0F000000)) == UINT32_C(0x0F000000)) {
    if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }
    return gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI); /* replace */
}
```

Dispatch helper shape: mask 0 → existing `gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI)` unchanged; registered service → `GBL_CPU_UNIT_HLE_SWI` + `gbl_cpu_schedule_sequential_fetch`; otherwise → `GBL_CPU_UNIT_HLE_STOP` with `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI`. `gbl_cpu_decode_thumb` is currently `static bool gbl_cpu_decode_thumb(const gbl_cpu_state *cpu, ...)` (`2480-2482`); pass the mask (or the machine) into it, while `gbl_cpu_decode` (`3107`) already has `machine`.

**Sequential fetch to reuse** (`src/cpu.c:892-906`):

```c
static bool gbl_cpu_schedule_sequential_fetch(gbl_cpu_unit *unit,
                                              uint32_t address, bool thumb)
{
    const uint8_t width = thumb ? (uint8_t)GBL_CPU_HALF_WIDTH
                                : (uint8_t)GBL_CPU_WORD_WIDTH;
    if (unit == NULL || !gbl_cpu_fetch_address_valid(address, width)) {
        return false;
    }
    unit->fetch_count = (uint8_t)1u;
    unit->fetch_width = width;
    unit->fetch_address[0] = address;
    unit->fetch_class[0] = GBL_BUS_CLASS_SEQUENTIAL;
    return gbl_cpu_refresh_cycle_cost(unit);
}
```

**Effect helpers to reuse** (`src/cpu.c:389-446`) — add literal effects for r0/r1/r3 and one status effect for Z. Never write `cpu->cpsr` or `cpu->r0_7` directly. `gbl_cpu_commit_effects` (`1048-1073`) applies them in order.

**Cycle policy integration** (`src/cpu.c:198-276` `gbl_cpu_unit_cost`, `4137-4294` `gbl_cpu_build_time_operations`, `3306-3389` `gbl_cpu_preflight`):
- Add the HLE `uint64_t` internal cycles into `gbl_cpu_unit_cost` (overflow-checked like `262-274`).
- Append one `GBL_TIME_OPERATION_INTERNAL` in `gbl_cpu_build_time_operations` (pattern at `4166-4177`).
- Include it in `expected_internal_cycles` in `gbl_cpu_preflight` (`3336-3337`) so the operation-count preflight matches.
- Charge once in the run loop at `src/cpu.c:5282-5294` (`gbl_bus_internal`) before data effects and the next fetch. Do **not** route through `gbl_cpu_enter_exception` (`714-779`), which writes SPSR/CPSR/LR/vector and stops (`746`, `757-777`).

**Run-loop success path** (`src/cpu.c:5393-5425`) — an HLE unit with one sequential fetch and no exception kind naturally falls into the generic branch:

```c
} else {
    gbl_cpu_commit_effects(&machine->cpu, &unit);
    machine->cpu.execution_address = machine->cpu.pipeline[1].address;
    machine->cpu.pipeline[0] = machine->cpu.pipeline[1];
    machine->cpu.pipeline[1] = fetched[0];
    machine->cpu.retired_instructions++;
    run_result.instructions++;
}
```

**Terminal HLE stop** — handle `GBL_CPU_UNIT_HLE_STOP` before preflight/effects (near `5120-5133`): set `machine->cpu.stopped = true`, `stop_reason = GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` or `GBL_CPU_STOP_HLE_CPUSET_GUARD`, `run_result.reason = gbl_cpu_stop_result(...)`, and break with 0 cycles/0 instructions and PC unchanged. Guard must be planned before any write (no partial memory mutation).

**Stop mapping switch** (`src/cpu.c:4053-4082`) — add both new values to the `GBL_RUN_REASON_GUEST_STOP` group:

```c
case GBL_CPU_STOP_UNSUPPORTED_HLE_SWI:
case GBL_CPU_STOP_HLE_CPUSET_GUARD:
    return GBL_RUN_REASON_GUEST_STOP;
```

---

### `runner/run.c` (adapter/classifier, request-response)

**Analog:** itself.

**Provider grammar to mirror** (`runner/run.c:390-429`) — the reader is grammar-only and registry-unaware (`hle:` names are comma-separated `[A-Za-z0-9_]` tokens). The new mapping must be exact-name and ignore unknown names (Assumption A10). Add a bounded `gbl_runner_hle_mask_from_provider(const char *provider)` near this function:

```c
static bool gbl_runner_bios_provider_valid(const char *value) { ... }
```

Mapping rules: `"none"` / `"project-stub"` / empty → mask 0; `hle:cpuset` (exact token) → `GBL_HLE_SERVICE_CPUSET`; any other `hle:` name → that token contributes 0 (HLE off for it); setter failure → harness failure with a stable reason.

**Where to apply** — after `gbl_machine_init` (`runner/run.c:2232`) and ROM load/identity checks, before the run loop. Mirror the failure shape at `2238-2241` (`machine-initialization-failed`) for a setter failure.

**Profile read already supplies the string** (`runner/run.c:2019-2040`); it copies into `result->bios_provider` (line 2039). Reuse that value rather than re-reading the file.

**Stop classifier switch** (`runner/run.c:1842-1894`) — add both named cases in the `GBL_RUN_REASON_GUEST_STOP` switch (currently ends at `1888`):

```c
case GBL_CPU_STOP_UNSUPPORTED_HLE_SWI: name = "unsupported-hle-swi"; break;
case GBL_CPU_STOP_HLE_CPUSET_GUARD: name = "hle-cpuset-guard"; break;
```

The result validator accepts any `^[a-z0-9]+(-[a-z0-9]+)*$` token (`cmake/CheckResult.cmake:2598`), so no result-contract change is needed.

---

### `tests/cpu_test.c` (test, in-process matrix)

**Analog:** the existing group harness and no-BIOS control.

**Group harness** (`tests/cpu_test.c:17810-17822`):

```c
typedef void (*cpu_test_function)(void);
typedef struct cpu_test_group {
    const char *selector;
    unsigned int assertion_count;
    size_t function_count;
    const cpu_test_function *functions;
} cpu_test_group;
#define CPU_TEST_GROUP(selector_name, assertions, function_list) \
    { selector_name, assertions, CPU_TEST_ARRAY_COUNT(function_list), function_list }
```

Add `static const cpu_test_function hle_functions[] = { ... };` and `CPU_TEST_GROUP("hle", N, hle_functions)` in `cpu_test_groups[]` (`18176-18238`). `test_case(bool, const char*)` is at `52`. Use `make_empty_image` / `write_word` / `machine_load` / `run_units` helpers already used by `test_exceptions` (`823-892`).

**No-BIOS control to keep green** (`tests/cpu_test.c:868-890`): with mask 0, assert `result.cycles == 15`, `instructions == 1`, `stop_reason == GBL_CPU_STOP_SWI_NO_BIOS`, `execution_address == 8`, SVC bank/SPSR written, and `last_exception.kind == GBL_EXCEPTION_SWI`. Add the HLE control asserting the inverse: no `GBL_TRACE_EXCEPTION`, no SVC/SPSR/bank change, `execution_address == next instruction`, `last_exception.kind == GBL_EXCEPTION_NONE`.

**HLE matrix cases** (HLE-04/05/06/07): ARM `EF0B0000` dispatch; ARM `EF00000B` → `unsupported-hle-swi`; condition-false ARM SWI → no-op; Thumb `DF0B` dispatch; copy/fill 16/32-bit; count 0 no-op with Z; guard source start/end below `0x02000000` → terminal stop with no writes; unaligned align-down; ignored control bits; overlap ascending order; cycle/mailbox determinism digest. Also add a `hle.determinism` selector that builds the image in memory and prints a digest.

---

### `tests/runner_test.c` (test, in-process + JSON)

**Analog:** `gbl_test_guest_stop_json_matrix` (`tests/runner_test.c:145-231`) and the instruction stop table (`236-251`).

**Stop-row table pattern** (`145-171`): add rows for the two new stops. For direct stops, set `machine.cpu.stopped/stop_reason` then call `gbl_runner_classify_guest_stop` and assert `result.reason`/`termination` and the JSON string.

**Instruction stop table** (`236-251`) currently maps `0xEFABCDEF` → `no-bios-swi` (mask 0) and `0xDFA5` → `no-bios-swi`. Add HLE rows: `EF0B0000` + `hle:cpuset` → success path; `EF00000B` + `hle:cpuset` → `unsupported-hle-swi`; guard case → `hle-cpuset-guard`; `hle:unknown` → HLE off (`no-bios-swi`).

**Profile test pattern** (`gbl_test_runner_profile`, `5605-5706`): `valid-hle.json` already asserts `hle:cpuset` is accepted (`5614`). Add mapping/classification assertions after `gbl_test_profile_execute`. Register new functions in `gbl_test_execute_all` (`5708`, e.g. next to `5739`).

---

### `tests/core.cmake` (config)

**Analog:** the selector loop (`tests/core.cmake:404-434`).

```cmake
foreach(selector IN ITEMS ... power.boundary)
  gbl_add_test(
    NAME cpu.${selector}
    LABELS cpu core unit
    COMMAND $<TARGET_FILE:cpu_test> ${selector})
endforeach()
```

Add `hle` to the `foreach` list. If `hle.determinism` is a separate selector, add a dedicated `gbl_add_test(NAME cpu.hle.determinism ...)` or fold it into the `hle` group.

---

### `tests/gates.cmake` (config)

**Analog:** the HLE registry gate block (`tests/gates.cmake:241-265`):

```cmake
set(GBL_HLE_CASE "${CMAKE_SOURCE_DIR}/tests/gates/hle_case.cmake")
gbl_add_test(NAME hle.lint LABELS gate hle
  COMMAND "${CMAKE_COMMAND}" "-DSERVICES=${CMAKE_SOURCE_DIR}/contracts/hle-services.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckHleServices.cmake")
foreach(case IN ITEMS ...)
  gbl_add_test(NAME hle.nc.${case} LABELS control hle
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_HLE_CASE}")
endforeach()
gbl_add_test(NAME hle.pos.copy LABELS hle positive
  COMMAND ${GBL_EVID_DRIVER} -DCASE=copy -P "${GBL_HLE_CASE}")
```

Add `hle.parity` here (positive + a mutation negative control) using the same `gbl_add_test` / label conventions.

---

### `tests/ci_gates.cmake` (config)

**Analog:** the Phase 45 Python unittest registration for ci+hygiene (`tests/ci_gates.cmake:37-45`):

```cmake
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.phase45.records.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase45_records
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase45.records.unit PROPERTIES TIMEOUT 60)
endif()
```

Register `gates.hle.parity.unit` the same way (Python is a hygiene-lane dependency; the check is hermetic, so that is the whole cost). Also add a routing control mirroring `tests/gates/phase45_routing.cmake` (checks the gate is in `tests/inventory/hygiene.txt` and selected by the hygiene preset label).

---

### `tests/gates/test_hle_parity.py` (new gate, transform)

**Analog:** `tests/gates/test_phase45_records.py` (unittest structure, real+mutated copies) and `tests/gates/phase45_records.py` (hermetic text reader).

**Structure to copy** (`test_phase45_records.py:1-45`): module docstring stating it is hermetic, `from __future__ import annotations`, `unittest`, `Path`, helper `real()`/`edit()`/`drop_line()`, and positive+negative tests. For parity:
- Read `contracts/hle-services.json` and the `src/hle_services.h` X-macro list (parse `X(name, swi, mask)`).
- Compare the name/SWI sets exactly; assert mask bit for `cpuset` is bit 0.
- Negative controls: missing service, extra service, wrong SWI, wrong mask bit, malformed table.
- Use `Path(__file__).resolve().parents[2]` (pattern at `phase45_records.py:21-24`) to locate the repo root. Keep the contract the authority.

---

### `tests/gates/hle_determinism.cmake` (new gate, fresh-process batch)

**Analog:** `tests/gates/determinism_case.cmake:300-361` (run the binary twice in separate processes, compare JSON/trace/cycles/instructions/semantic).

**Pattern:** run the `cpu_test hle.determinism` selector twice with identical inputs, compare the printed digest/trace/cycles/mailbox; add a mutation control that flips one input and proves the comparison goes red. Registration follows `tests/determinism.cmake:67-80`:

```cmake
foreach(case IN ITEMS repeat-process controls)
  ...
  gbl_add_test(NAME "${test_name}" LABELS determinism gate integration
    COMMAND "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
      "-DCASE=${case}" -P "${CMAKE_SOURCE_DIR}/tests/gates/determinism_case.cmake")
endforeach()
```

Do not compare whole `gbl_machine` structs across independent instances (pointer/allocator fields); use the canonical comparison / bounded digest (`tests/state_check.h`).

---

### Inventory files (config)

**Analog:** sorted `<name> <labels>` rows, e.g. `tests/inventory/hygiene.txt:44-58` (`hle.*`) and `tests/inventory/ci.txt:986-998`.

Add rows in byte-sorted order to all applicable lanes:
- `tests/inventory/ci.txt` — `cpu.hle`, `hle.parity`, `hle.parity.nc.*`, `hle.parity.pos.*`, `hle.determinism`.
- `tests/inventory/asan.txt` — the core `cpu.hle` selector if it runs in asan.
- `tests/inventory/hygiene.txt` — the Python parity unit + routing gate (hygiene-safe, no build).

Keep labels sorted; a missing/mismatched row fails the inventory gate.

---

### `docs/profile-agb-hle.md` / `docs/evidence-contract.md` (docs)

**Analog:** the stale sentences identified in Pitfall 13 (`docs/profile-agb-hle.md:44-47`, `docs/evidence-contract.md:484`). Update or explicitly defer to Phase 49; do not leave a checked-in doc contradicting shipped behavior.

---

## Shared Patterns

### Seam validation (setter + mask)
**Source:** `src/machine.c:5943-5954`.
**Apply to:** `gbl_machine_set_hle_services`, runner mapping, every test that enables HLE.
Validate `machine != NULL && machine->initialized` and reject unknown bits before mutating; mask 0 is the exact no-BIOS path.

### Stop vocabulary + exhaustive switches
**Source:** `include/gamebloke/gamebloke.h:598-616`; switches at `src/cpu.c:4053-4082` and `runner/run.c:1859-1889`.
**Apply to:** every new stop value. Two exhaustive switches must gain cases; `-Wswitch` will catch a miss.

### Unit effect commit (registers + flags)
**Source:** `src/cpu.c:389-446`, `1048-1073`.
**Apply to:** the CpuSet handler. Use literal register effects for r0/r1/r3 and one status effect for Z; never poke CPSR/registers directly.

### Time authority
**Source:** `src/bus.c:1194-1217` (`gbl_bus_internal`), `src/cpu.c:5282-5294`.
**Apply to:** the HLE fixed cycle policy. Charge exactly once through the canonical time authority; preflight the budget before any write.

### Region-accurate memory projection
**Source:** `src/bus.c:758-809` (read), `811-893` (write lane), header `928-940`.
**Apply to:** CpuSet source reads and destination writes. No per-unit `gbl_bus_read`/`gbl_bus_write` loop (unbounded bus cost, exceeds the 16-slot/20-op unit model).

### Decode-time dispatch (not exception entry)
**Source:** `src/cpu.c:2500-2502`, `3196-3206`; forbidden path `714-779`.
**Apply to:** both SWI sites. A registered service must schedule a normal sequential unit, never `GBL_EXCEPTION_SWI`.

### Test group + gate registration
**Source:** `tests/cpu_test.c:17810-17822`/`18176-18238`, `tests/core.cmake:404-434`, `tests/ci_gates.cmake:37-45`, `tests/gates.cmake:241-265`.
**Apply to:** the new HLE matrix, parity gate, determinism gate, and inventory rows.

---

## No Analog Found

Files with no exact in-tree match (planner should follow RESEARCH patterns plus the partial analogs above):

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `src/hle.c` | service handler | transform | No HLE execution file exists; the closest code is the CPU unit-effect model and bus helpers. Optional if the handler lives in `src/cpu.c`. |
| `src/hle_services.h` | closed registry | transform | No X-macro service table exists; closest is the pinned CMake validator set and the internal-header convention. |
| `tests/gates/test_hle_parity.py` | parity gate | transform | No C-table↔JSON parity gate exists; closest is the Phase 45 hermetic text-record gate (different input shape). |
| `tests/gates/hle_determinism.cmake` | determinism gate | fresh-process batch | No core-binary digest gate exists; closest is the runner-level `determinism_case.cmake`. |

## Metadata

**Analog search scope:** `include/gamebloke/`, `src/`, `runner/`, `tests/`, `tests/gates/`, `cmake/`, `contracts/`, `profiles/`.
**Files scanned:** 20 (all analog paths verified git-tracked; no gitignored mirror paths used).
**Pattern extraction date:** 2026-12-09.
**Key risk reminders for the planner:** ARM service is bits 23:16 (`EF0B0000`), not `& 0xFF`; charge the HLE cycle once; guard/count-0 planned before any write; keep `SWI_NO_BIOS` byte-identical at mask 0; update both exhaustive stop switches and the lane inventories.
