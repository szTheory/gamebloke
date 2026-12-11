# Phase 53: CpuFastSet and Runner/Result/Evidence Integration - Pattern Map

**Mapped:** 2026-12-10
**Files analyzed:** 18 (16 modify, 1 new gate, 1 new fixture function inside an existing file)
**Analogs found:** 18 / 18 (all files have a direct in-tree analog; the CpuSet chain is the template)

> Tracked-source gate (#3645): every analog below was verified with
> `git ls-files -- <path>` and is tracked source. No `.gsd/capabilities/` mirror
> paths are referenced.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/cpu.c` | core / HLE service planner+executor | request-response (memory transform) | `gbl_cpu_hle_plan_cpuset` + `gbl_cpu_hle_swi_execute_cpuset` in same file | exact (same seam) |
| `src/hle_services.h` | config (closed registry) | transform (token-paste dispatch) | existing `cpuset` row | exact |
| `include/gamebloke/gamebloke.h` | model / public enum | n/a (constants) | `GBL_CPU_STOP_HLE_CPUSET_GUARD` | exact |
| `runner/run.c` | runner adapter | request-response (result serialization) | `hle-cpuset-guard` token arm | exact |
| `tests/cpu_test.c` | test (unit, TAP) | request-response | `test_hle_cpuset_*` suite + group array | exact |
| `tests/runner_test.c` | test (unit, runner) | request-response | `EF0C0000` stop-expectation case | exact |
| `tests/fixtures/instruction_image.c` | fixture generator | file-I/O (owned ROM bytes) | `make_hle_cpuset_image` + `generate_all` emit | exact |
| `tests/gates/hle_runner_cpufastset.cmake` (new) | test gate | file-I/O + process exec | `tests/gates/hle_runner.cmake` | exact |
| `tests/gates/runner_relocation.cmake` | test gate (installed consumer) | file-I/O + process exec | `gbl_check_relocation_hle` | exact |
| `tests/core.cmake` | config (CTest registration) | n/a | `hle.runner.cpuset` + selector `foreach` | exact |
| `tests/inventory/ci.txt` | config (CI inventory) | n/a (sorted text) | existing `cpu.hle*` / `hle.runner.cpuset` rows | exact |
| `contracts/hle-services.json` | contract (authority) | n/a (JSON) | `cpuset` service object | role-match |
| `contracts/hle-evidence.json` | contract (evidence manifest) | n/a (JSON) | existing `checks` array | exact |
| `cmake/GenerateFixtureIndex.cmake` | build script | transform + file-I/O | `hle_cpuset_control_supplied` chain | exact |
| `CMakeLists.txt` | build config | n/a | `GBL_OWNED_FIXTURE_NAMES` / `GBL_FIXTURE_INDEX_COMMAND` | exact |
| `tests/gates/test_hle_parity.py` | test gate (parity) | transform (parse/compare) | `PLANNERS` map + wrong-tag control | exact |
| `docs/profile-agb-hle.md` | docs | n/a | existing cpufastset paragraph | exact |
| `docs/evidence-contract.md` | docs | n/a | existing `cpuset` copy/fill sentence | exact |

## Pattern Assignments

### `src/cpu.c` (core / HLE planner+executor, request-response)

**Analog:** the CpuSet path in the same file. Do **not** share its decode; copy the
seam and change the policy (32-bit always, rounded count, no `r3`).

**Constants** (lines 32-51) — clone this block with cpufastset names. Note CpuSet's
`WIDTH32_BIT` and `R3_RESULT` must NOT be reused:
```c
/* src/cpu.c:35-51 */
#define GBL_HLE_DISPATCH_CYCLES UINT64_C(4)
#define GBL_HLE_CYCLES_PER_HALFWORD UINT64_C(1)
#define GBL_HLE_CYCLES_PER_WORD UINT64_C(2)

#define GBL_HLE_CPUSET_COUNT_MASK UINT32_C(0x001FFFFF)
#define GBL_HLE_CPUSET_FILL_BIT UINT32_C(0x01000000)
#define GBL_HLE_CPUSET_WIDTH32_BIT UINT32_C(0x04000000)
#define GBL_HLE_CPUSET_GUARD_BASE UINT32_C(0x02000000)
#define GBL_HLE_CPUSET_R3_RESULT UINT32_C(0x170)
```

**Planner enum + lowercase alias** (lines 146-160) — add `CPUFASTSET = 6` and the
token-paste alias; the lookup at 2577-2588 needs no change:
```c
/* src/cpu.c:146-160 */
typedef enum gbl_hle_planner {
    GBL_HLE_PLANNER_NONE = 0,
    GBL_HLE_PLANNER_CPUSET = 1,
    GBL_HLE_PLANNER_IRQ = 2,
    GBL_HLE_PLANNER_HALT = 3,
    GBL_HLE_PLANNER_INTRWAIT = 4,
    GBL_HLE_PLANNER_VBLANKINTRWAIT = 5
} gbl_hle_planner;

#define GBL_HLE_PLANNER_none GBL_HLE_PLANNER_NONE
#define GBL_HLE_PLANNER_cpuset GBL_HLE_PLANNER_CPUSET
```
Add `GBL_HLE_PLANNER_CPUFASTSET = 6` and `#define GBL_HLE_PLANNER_cpufastset
GBL_HLE_PLANNER_CPUFASTSET`.

**Plan struct** (lines 162-179) — reuse `source_address`, `destination_address`,
`count` (store the *rounded* count), `unit_width` (4), `fill`:
```c
/* src/cpu.c:165-179 */
typedef struct gbl_hle_plan {
    gbl_hle_planner planner;
    uint32_t source_address;
    uint32_t destination_address;
    uint32_t count;
    uint8_t unit_width;
    bool fill;
    ...
} gbl_hle_plan;
```

**Planner shape** (analog lines 2591-2676). Read registers via
`gbl_cpu_read_register(cpu, idx, unit->instruction_address,
GBL_CPU_PC_READ_NORMAL)`, set the plan tag, decide guard/round/cycles/effects, and
never mutate the machine. CpuSet's count-0 and guard branches (2623-2646) are the
structural template, but CpuFastSet differs: count 0 is a terminal stop (project
decision A1), and the guard span uses the **rounded** count:
```c
/* src/cpu.c:2634-2646 — structure to copy, policy to change */
{
    const uint32_t source_span =
        fill ? (uint32_t)unit_width : count * (uint32_t)unit_width;
    const uint32_t source_end = source + source_span;
    if (source < GBL_HLE_CPUSET_GUARD_BASE ||
        source_end < GBL_HLE_CPUSET_GUARD_BASE) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_CPUSET_GUARD;
        return gbl_cpu_add_status_effect(unit, GBL_CPU_CPSR_Z, GBL_CPU_CPSR_Z);
    }
}
```
CpuFastSet guard span: `fill ? 4u : rounded * 4u`, `rounded = (count + 7u) & ~7u`.
Charge `GBL_HLE_DISPATCH_CYCLES + rounded * GBL_HLE_CYCLES_PER_WORD` (2628-2651 is
the pattern). Add literal `r0`/`r1` effects with
`gbl_cpu_add_literal_register_effect` (2658-2674); emit **no `r3` effect** (do not
copy 2658-2661).

**Dispatch switch** (lines 3084-3100) — add a `GBL_HLE_PLANNER_CPUFASTSET` case that
mirrors the CpuSet case exactly (set kind, call planner, schedule sequential fetch
only while still `HLE_SWI`):
```c
/* src/cpu.c:3086-3100 */
switch (gbl_cpu_hle_service_planner(service)) {
case GBL_HLE_PLANNER_CPUSET:
    unit->kind = GBL_CPU_UNIT_HLE_SWI;
    if (!gbl_cpu_hle_plan_cpuset(machine, unit)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
        !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, thumb)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
    }
    return true;
```

**Executor** (analog lines 5529-5610) — duplicate the loop; keep the CpuSet body
byte-identical (do not refactor to share). Fixed alignment mask `unit_width - 1`,
fill reads one word once, loop iterates `plan->count` (rounded) and writes each
lane via `gbl_bus_project_write_lane`, then `machine->open_bus = open_bus`:
```c
/* src/cpu.c:5573-5608 — loop/commit shape to duplicate */
for (index = 0u; index < plan->count; ++index) {
    ...
    destination = destination_base + index * (uint32_t)plan->unit_width;
    for (lane = 0u; lane < (uint32_t)plan->unit_width; ++lane) {
        (void)gbl_bus_project_write_lane(
            machine, destination + lane,
            (uint8_t)((value >> (lane * 8u)) & UINT32_C(0xFF)),
            plan->unit_width);
    }
}
machine->open_bus = open_bus;
```

**Executor dispatcher** (lines 5652-5675) — add the new case:
```c
/* src/cpu.c:5662-5674 */
switch (unit->hle_plan.planner) {
case GBL_HLE_PLANNER_CPUSET:
    return gbl_cpu_hle_swi_execute_cpuset(machine, unit, time_preview);
case GBL_HLE_PLANNER_HALT:
    return gbl_cpu_hle_swi_execute_halt(machine);
...
```

**Guard commit condition** (lines 6080-6085) — if the cpufastset guard sets `Z`,
extend this condition (open question 2); otherwise leave it:
```c
/* src/cpu.c:6080-6085 */
if (unit.kind == GBL_CPU_UNIT_HLE_STOP &&
    unit.hle_stop_reason == GBL_CPU_STOP_HLE_CPUSET_GUARD) {
    gbl_cpu_commit_effects(&machine->cpu, &unit);
}
```

**Stop-result mapping** (lines 4750-4770) — add the new stop reason to the
`GBL_RUN_REASON_GUEST_STOP` case list.

---

### `src/hle_services.h` (config / registry)

**Analog:** the existing `cpuset` row (lines 20-26). Change only the cpufastset
planner tag from `none` to `cpufastset` and update the comment vocabulary:
```c
/* src/hle_services.h:20-26 */
#define GBL_HLE_SERVICE_TABLE(X) \
    X(cpuset, swi, 11u, GBL_HLE_SERVICE_CPUSET, cpuset) \
    X(cpufastset, swi, 12u, GBL_HLE_SERVICE_CPUFASTSET, none) \
    X(halt, swi, 2u, GBL_HLE_SERVICE_HALT, halt) \
    ...
```
The token-paste lookup in `src/cpu.c:2581-2587` turns the tag into
`GBL_HLE_PLANNER_cpufastset`, so the alias from the enum block is mandatory.

---

### `include/gamebloke/gamebloke.h` (model / public enum)

**Analog:** `GBL_CPU_STOP_HLE_CPUSET_GUARD` (line 617). Add
`GBL_CPU_STOP_HLE_CPUFASTSET_GUARD` as the next enum value (append at 625 to avoid
renumbering existing values). The mask bit `GBL_HLE_SERVICE_CPUFASTSET` already
exists (line 634):
```c
/* include/gamebloke/gamebloke.h:616-626 */
GBL_CPU_STOP_UNSUPPORTED_HLE_SWI = 17,
GBL_CPU_STOP_HLE_CPUSET_GUARD = 18,
GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED = 19,
...
GBL_CPU_STOP_HLE_IRQ_NESTED = 26
```

---

### `runner/run.c` (runner adapter, request-response)

**Analog:** the `hle-cpuset-guard` token arm (lines 1984-1986). Add a
`GBL_CPU_STOP_HLE_CPUFASTSET_GUARD` case with `name = "hle-cpufastset-guard";`:
```c
/* runner/run.c:1984-1989 */
case GBL_CPU_STOP_HLE_CPUSET_GUARD:
    name = "hle-cpuset-guard";
    break;
case GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED:
    name = "hle-service-not-implemented";
    break;
```

---

### `tests/cpu_test.c` (test / unit, request-response)

**Analog:** the `test_hle_cpuset_*` suite (lines 18332-18860) and the group arrays
(20745-20767, 20862).

**Prepare helper** (lines 18312-18330) — clone as `hle_prepare_arm_cpufastset`
with opcode `0xEF0C0000` and mask `GBL_HLE_SERVICE_CPUFASTSET`:
```c
/* tests/cpu_test.c:18312-18330 */
static bool hle_prepare_arm_cpuset(gbl_machine *machine,
                                   uint8_t image[TEST_IMAGE_SIZE],
                                   uint32_t r0, uint32_t r1, uint32_t r2,
                                   uint32_t cpsr)
{
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF0B0000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) { return false; }
    prepare_arm_instruction(machine, UINT32_C(0xEF0B0000), cpsr);
    machine->cpu.r0_7[0] = r0; machine->cpu.r0_7[1] = r1;
    machine->cpu.r0_7[2] = r2;
    return gbl_machine_set_hle_services(machine, GBL_HLE_SERVICE_CPUSET) ==
           GBL_TIME_STATUS_OK;
}
```

**Cycle/effect assertion shape** (lines 18519-18535) — same `run_units` +
`result.internal_cycles` + register postcondition style. For CpuFastSet assert
`rounded` iteration and documented overshoot.

**Guard assertion shape** (lines 18788-18801) — same terminal-stop shape:
```c
/* tests/cpu_test.c:18788-18796 */
test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
              result.termination == GBL_RUN_STOPPED &&
              result.reason == GBL_RUN_REASON_GUEST_STOP &&
              result.cycles == 0u && result.instructions == 0u &&
              machine.cpu.stopped &&
              machine.cpu.stop_reason == GBL_CPU_STOP_HLE_CPUSET_GUARD &&
              machine.cpu.execution_address == UINT32_C(0x08000000),
          "source start below 0x02000000 stops hle-cpuset-guard at the SWI PC");
```

**Group registration** (lines 20745-20767, 20862-20864) — replace
`test_hle_cpufastset_named_stop` (18161-18209) with the real tests; update the
`hle` group count and add a new `hle.cpufastset` group:
```c
/* tests/cpu_test.c:20745-20750, 20862 */
static const cpu_test_function hle_functions[] = {
    test_hle_setter_refusal,
    ...
    test_hle_cpufastset_named_stop,   /* replace */
    ...
};
...
CPU_TEST_GROUP("hle", 95u, hle_functions),
```
Add `static const cpu_test_function hle_cpufastset_functions[] = {...};` and
`CPU_TEST_GROUP("hle.cpufastset", N, hle_cpufastset_functions)`.

---

### `tests/runner_test.c` (test / unit, runner)

**Analog:** the `EF0C0000` case (lines 272-281). With the service implemented,
replace the `hle-service-not-implemented` expectation (use count 0 to trigger the
guard stop, or a guard address):
```c
/* tests/runner_test.c:272-281 */
{ 0xEF00000Bu, false, "unsupported-hle-swi", 0u, "hle:cpuset" },
{ 0xEF0C0000u, false, "hle-service-not-implemented", 0u,
  "hle:cpufastset" },
{ 0xEF00000Bu, false, "no-bios-swi", 1u, "none" }
```

---

### `tests/fixtures/instruction_image.c` (fixture generator, file-I/O)

**Analog:** `make_hle_cpuset_image` (lines 596-674) and its emit (752-757).

**Offsets** (lines 578-582) — either reuse the cpuset offsets in a separate image
or add `HLE_CPUFASTSET_*` constants; the generator writes into a fresh zeroed
`IMAGE_SIZE` buffer each call, so reuse is safe:
```c
/* tests/fixtures/instruction_image.c:578-582 */
HLE_CPUSET_MAILBOX_OFFSET = 0xC0u,
HLE_CPUSET_CODE_OFFSET = 0x138u,
HLE_CPUSET_DATA_OFFSET = 0x1B8u
```

**Image builder shape** (lines 603-674): zero the image, set the direct-start
branch, redirect the entry branch, seed fixed data, build the ARM block, verify
in-guest, branch to the mailbox, and `put_arm_mailbox(..., 4802, true)`:
```c
/* tests/fixtures/instruction_image.c:603-624, 631-641, 656, 671-672 */
static bool make_hle_cpuset_image(uint8_t image[IMAGE_SIZE])
{
    ...
    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_u32(image, ARM_ENTRY_OFFSET,
            UINT32_C(0xEA000000) |
                ((uint32_t)((HLE_CPUSET_CODE_OFFSET - 8u) / 4u)));
    put_u32(image, HLE_CPUSET_DATA_OFFSET, copy_value);
    ...
    arm_load_literal(&builder, 0u, copy_source, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, copy_destination, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, copy_control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xEF0B0000)); /* SWI 0x0B CpuSet */
    ...
    arm_emit_unconditional_branch_to(&builder, HLE_CPUSET_MAILBOX_OFFSET);
    ...
    put_arm_mailbox(image, HLE_CPUSET_MAILBOX_OFFSET, UINT32_C(2),
                    UINT32_C(4801), true);
    return true;
}
```
For CpuFastSet: emit `0xEF0C0000`, use a non-multiple-of-8 count (e.g. 1) to
exercise rounding (assumption A6), seed words beyond the logical destination, and
use a new `case_id` (e.g. `4802`). The literal-pool capacity guard at 665-667
must remain.

**Emit** (lines 752-757):
```c
/* tests/fixtures/instruction_image.c:752-757 */
if (!make_hle_cpuset_image(image)) {
    fputs("instruction-image: could not assemble HLE CpuSet guest\n", stderr);
    return false;
}
okay = write_image(directory, "owned-hle-cpuset.gba", image) && okay;
```
Add the cpufastset call + `write_image(directory, "owned-hle-cpufastset.gba",
image)`.

---

### `tests/gates/hle_runner_cpufastset.cmake` (new gate, file-I/O + process exec)

**Analog:** `tests/gates/hle_runner.cmake` (whole file, 133 lines). Clone its
structure: required-input check (7-25), `expect_json_field`/`run_json` helpers
(27-71), happy path (75-83), mask-0 control (121-124), and the one-JSON-line /
no-host-path assertions (61-69).

**Happy path + mask-0 control** (lines 75-83, 121-124):
```cmake
# tests/gates/hle_runner.cmake:75-83
run_json(hle-pass 0 PASS guest-mailbox-pass
  --rom "${hle_rom}"
  --fixture synthetic-control-hle-cpuset
  --cycles 1000
  --profile "${profile}")
expect_json_field("${HLE_JSON}"
  "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq" claim bios_provider)
expect_json_field("${HLE_JSON}" "pass" semantic state)
expect_json_field("${HLE_JSON}" "4801" semantic case_id)
```
```cmake
# tests/gates/hle_runner.cmake:121-124
# Control 1: the same ROM with no HLE profile stops on the no-BIOS SWI path.
run_json(no-hle 1 GUEST_STOP no-bios-swi
  --rom "${hle_rom}"
  --cycles 1000)
```
For cpufastset, set `hle_rom` to `owned-hle-cpufastset.gba`, fixture
`synthetic-control-hle-cpufastset`, `semantic case_id` to the new id, and keep the
mask-0 control. Optionally add a guard control asserting
`hle-cpufastset-guard`.

---

### `tests/gates/runner_relocation.cmake` (installed-consumer gate)

**Analog:** `gbl_check_relocation_hle` (lines 443-481). It runs the moved runner
with the installed profile, then asserts `GUEST_STOP` / `unregistered-content`,
the full provider, `semantic.state=pass`, and `case_id=4801`:
```cmake
# tests/gates/runner_relocation.cmake:443-449, 451-457, 465-474
set(hle_fixture "${BIN}/generated/fixtures/owned-hle-cpuset.gba")
...
execute_process(
  COMMAND ${clean_env} "${installed_runner}" --rom "${hle_fixture}"
    --profile "${installed_profile}" --cycles 1000
  ...)
...
string(JSON provider GET "${hle_json}" claim bios_provider)
string(JSON semantic_state GET "${hle_json}" semantic state)
string(JSON case_id GET "${hle_json}" semantic case_id)
if(NOT status STREQUAL "GUEST_STOP" OR
    NOT reason STREQUAL "unregistered-content" OR
    NOT provider STREQUAL "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq" OR
    NOT semantic_state STREQUAL "pass" OR
    NOT case_id STREQUAL "4801")
```
Add a second `execute_process` run of `owned-hle-cpufastset.gba` asserting the same
provider and the new case id. Note the `clean_env` must be rebuilt locally inside
this function (lines 418-426) because the caller's is function-scoped.

---

### `tests/core.cmake` (config / CTest registration)

**Analog:** `hle.runner.cpuset` (lines 109-114) and the selector `foreach`
(434-440).
```cmake
# tests/core.cmake:109-114
gbl_add_test(
  NAME hle.runner.cpuset
  LABELS gate hle integration runner
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -P "${CMAKE_SOURCE_DIR}/tests/gates/hle_runner.cmake")
```
Add `hle.runner.cpufastset` next to it, and add `hle.cpufastset` to the selector
`foreach` list (line 434-435, alongside `hle hle.irq hle.wait`). Do **not** add a
new Python gate; parity/evidence gates already exist in `tests/ci_gates.cmake:82-94`.

---

### `tests/inventory/ci.txt` (config / sorted inventory)

**Analog rows** (lines 126-129, 1012). The file must stay sorted
(`cmake/InventoryCompare.cmake` rejects unsorted input):
```
cpu.hle core,cpu,unit
cpu.hle.determinism core,cpu,unit
cpu.hle.irq core,cpu,unit
cpu.hle.wait core,cpu,unit
...
hle.runner.cpuset gate,hle,integration,runner
```
Add `cpu.hle.cpufastset core,cpu,unit` after `cpu.hle` (alphabetical) and
`hle.runner.cpufastset gate,hle,integration,runner` before `hle.runner.cpuset`.

---

### `contracts/hle-services.json` (contract / authority)

**Analog:** the `cpuset` object (lines 4-25). Replace cpufastset's `return` prose
(lines 26-41) with the implemented behavior. `CheckHleServices.cmake:49-57`
validates schema/name/kind/SWI/encoding/identity/ceiling, not the prose:
```json
{
  "name": "cpufastset",
  "kind": "swi",
  "swi": 12,
  "encodings": { "thumb": "DF0C", "arm": "EF0C0000" },
  "identity_basis": "secondary-source-qualified",
  "identity_sources": [
    "GBATEK BIOS Functions",
    "GBA BIOS Reference, SWI 0x0C CpuFastSet"
  ],
  "return": "registered in Phase 50 but not implemented; ...",
  "evidence_ceiling": "secondary-source-qualified identity; specification-based semantics; no Nintendo BIOS equivalence"
}
```
Add `parameters` and `guard` fields mirroring the `cpuset` object, with the
CpuFastSet decode (21-bit count, bit 24 fill, no bit 26, 8-word rounding, rounded
guard, count-0 abort, r0/r1 advance, r2 preserved, r3 unspecified).

---

### `contracts/hle-evidence.json` (contract / evidence manifest)

**Analog:** the `checks` array (lines 19-30). Add `"cpu.hle.cpufastset"` and
`"hle.runner.cpufastset"` in sorted position. Keep the single `fixture` object
(assumption A5); `tests/gates/test_hle_evidence.py` reconciles both directions:
```json
{
  "checks": [
    "cpu.hle",
    "cpu.hle.cpufastset",
    "cpu.hle.determinism",
    ...
    "hle.runner.cpufastset",
    "hle.runner.cpuset",
    ...
  ]
}
```
The reverse rule (`test_hle_evidence.py:174-184`) fails if a new non-control
`cpu.hle*` / `hle.*` CI row is missing here, so add both together.

---

### `cmake/GenerateFixtureIndex.cmake` (build script, transform + file-I/O)

**Analog:** the `hle_cpuset` chain, four edits:
1. Detect the variable (lines 67-73):
```cmake
set(hle_cpuset_control_supplied FALSE)
if(DEFINED GBL_CONTROL_HLE_CPUSET_IMAGE AND
    NOT "${GBL_CONTROL_HLE_CPUSET_IMAGE}" STREQUAL "")
  set(hle_cpuset_control_supplied TRUE)
  get_filename_component(GBL_CONTROL_HLE_CPUSET_IMAGE
    "${GBL_CONTROL_HLE_CPUSET_IMAGE}" ABSOLUTE)
endif()
```
2. Append the id (lines 216-218):
```cmake
if(hle_cpuset_control_supplied)
  list(APPEND control_ids synthetic-control-hle-cpuset)
endif()
```
3. Branch to set image/source/bios (lines 302-305):
```cmake
elseif(control_id STREQUAL "synthetic-control-hle-cpuset")
  set(control_image "${GBL_CONTROL_HLE_CPUSET_IMAGE}")
  set(control_source_path "generated/fixtures/owned-hle-cpuset.gba")
  set(control_bios "none")
```
4. Add the check pair (lines 484-487):
```cmake
if(hle_cpuset_control_supplied)
  list(APPEND control_checks
    "synthetic-control-hle-cpuset|${GBL_CONTROL_HLE_CPUSET_IMAGE}")
endif()
```
The default synthetic license row (lines 220-222) applies automatically.

---

### `CMakeLists.txt` (build config)

**Analog:** `GBL_OWNED_FIXTURE_NAMES` (lines 409-425) and
`GBL_FIXTURE_INDEX_COMMAND` (lines 571-593):
```cmake
# CMakeLists.txt:416
owned-hle-cpuset.gba
# CMakeLists.txt:577
"-DGBL_CONTROL_HLE_CPUSET_IMAGE=${GBL_FIXTURE_DIR}/owned-hle-cpuset.gba"
```
Add `owned-hle-cpufastset.gba` to the list and
`-DGBL_CONTROL_HLE_CPUFASTSET_IMAGE=${GBL_FIXTURE_DIR}/owned-hle-cpufastset.gba`
to the command.

---

### `tests/gates/test_hle_parity.py` (parity gate, transform)

**Analog:** the `PLANNERS` map (lines 82-88) and the wrong-tag control
(516-521). Add `"cpufastset": "cpufastset"` to `PLANNERS`; update the negative
control because `"GBL_HLE_SERVICE_CPUFASTSET, none)"` no longer exists:
```python
# tests/gates/test_hle_parity.py:82-88
PLANNERS = {
    "cpuset": "cpuset",
    "irq": "irq",
    "halt": "halt",
    "intrwait": "intrwait",
    "vblankintrwait": "vblankintrwait",
}
```
```python
# tests/gates/test_hle_parity.py:516-521
def test_wrong_planner_fails(self) -> None:
    table = edit(real(HEADER), "GBL_HLE_SERVICE_CPUFASTSET, none)",
                 "GBL_HLE_SERVICE_CPUFASTSET, cpuset)")
    findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
    self.assertTrue(any("cpufastset planner tag" in finding
                        for finding in findings), findings)
```
Change the edit target to the new tag (e.g. `"CPUFASTSET, cpufastset)"` →
`"CPUFASTSET, cpuset)"`).

---

### `docs/profile-agb-hle.md` (docs)

**Analog:** lines 43-54. Replace "cpufastset is the remaining
registered-but-unimplemented service..." with implemented behavior, and keep the
non-claims. The pinned `hle.services` sentence at line 92 must stay exactly
`... list names \`cpuset\`, \`cpufastset\`, \`halt\`, \`intrwait\`,
\`vblankintrwait\`, \`irq\`.`:
```markdown
<!-- docs/profile-agb-hle.md:45-54 -->
This profile declares `hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`
as its BIOS provider, so the claim names the authored HLE services instead of a
BIOS. ... cpufastset is the remaining registered-but-unimplemented service, ...
```

---

### `docs/evidence-contract.md` (docs)

**Analog:** lines 484-488. Update "`cpuset` copy/fill" to mention cpufastset
alongside cpuset; `tests/gates/phase49_evidence.py` audits this file for
overclaims:
```markdown
<!-- docs/evidence-contract.md:484-488 -->
Authored, specification-based HLE
dispatch and `cpuset` copy/fill run deterministically without fetching a BIOS
vector; no Nintendo BIOS bytes are executed, ...
```

## Shared Patterns

### Registry token-paste dispatch
**Source:** `src/cpu.c:2577-2588` (`GBL_HLE_PLANNER_LOOKUP`) + `src/hle_services.h:20-26`
**Apply to:** `src/hle_services.h` and the `src/cpu.c` planner enum.
The registry tag must be a valid C token that pastes to `GBL_HLE_PLANNER_<tag>`;
the lowercase alias is mandatory and the lookup itself is generic.

### Plan-at-decode / execute-at-commit
**Source:** `src/cpu.c:2591-2676` (plan) and `5529-5610` (execute)
**Apply to:** the new `gbl_cpu_hle_plan_cpufastset` / `gbl_cpu_hle_swi_execute_cpufastset`.
The planner writes no memory; the executor re-decodes nothing. Guard, rounding,
cycles, and register effects are decided at plan time.

### Named terminal stop writes nothing
**Source:** `src/cpu.c:2639-2645`, `6080-6085`; `runner/run.c:1984-1989`
**Apply to:** `GBL_CPU_STOP_HLE_CPUFASTSET_GUARD` in `gamebloke.h`, the run-loop
commit condition, and the runner token. Refusal sets the named reason before any
read/write; only the (optional) `Z` effect is committed.

### Evidence registration chain
**Source:** `tests/fixtures/instruction_image.c:752-757` → `CMakeLists.txt:409-425,
571-593` → `cmake/GenerateFixtureIndex.cmake:67-73,216-218,302-305,484-487` →
`tests/gates/hle_runner.cmake` → `tests/core.cmake:109-114,434-440` →
`tests/inventory/ci.txt` → `contracts/hle-evidence.json` →
`tests/gates/runner_relocation.cmake:443-481`.
**Apply to:** the new `owned-hle-cpufastset.gba`. Every link must land in the same
change or the parity/evidence gates fail (`gates.hle.parity.unit`,
`gates.hle.evidence.unit`).

### Mask-0 control
**Source:** `tests/gates/hle_runner.cmake:121-124`
**Apply to:** the new runner gate. The same ROM with no profile must stop
`GUEST_STOP`/`no-bios-swi`, proving the provider (not the ROM) enables HLE.

### Bus projection, not raw memory
**Source:** `src/cpu.c:5561-5603` (`gbl_bus_project_read` /
`gbl_bus_project_write_lane`)
**Apply to:** the cpufastset executor. Never `memcpy` or write a raw IWRAM pointer;
the projector owns region mapping, I/O no-op, open-bus chaining, and alignment.

## No Analog Found

None. Every file in this phase clones an existing `cpuset` or gate seam. The only
new file, `tests/gates/hle_runner_cpufastset.cmake`, is a direct clone of
`tests/gates/hle_runner.cmake`.

## Metadata

**Analog search scope:** `src/`, `include/gamebloke/`, `runner/`, `tests/`
(`cpu_test.c`, `runner_test.c`, `fixtures/`, `gates/`, `inventory/`), `cmake/`,
`contracts/`, `docs/`, root `CMakeLists.txt`.
**Files scanned:** 18 tracked files (verified with `git ls-files`).
**Pattern extraction date:** 2026-12-10.
