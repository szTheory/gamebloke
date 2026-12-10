# Phase 52: Halt and IntrWait/VBlankIntrWait - Pattern Map

**Mapped:** 2026-12-10
**Files analyzed:** 11 modified, 0 new
**Analogs found:** 11 / 11 (all analogs are in-repo and git-tracked)

All paths below are repo-relative under `/Users/jon/projects/gamebloke` and were
verified with `git ls-files`; no gitignored mirror paths are named.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/cpu.c` | core service / HLE dispatch | request-response (decode plan -> commit execute) + event-driven (wait/IRQ) | Same file: CpuSet planner (`2580-2660`), IRQ entry planner/executor (`2795-2911`), wait function (`5253-5358`) | exact (in-file extension) |
| `src/hle_services.h` | registry / config | transform (closed table) | Same file: existing `X(...)` rows (`18-24`) | exact |
| `include/gamebloke/gamebloke.h` | model / state | transform (state struct) | Same file: IRQ trampoline fields (`764-773`) | exact |
| `tests/cpu_test.c` | test | request-response (synthetic image -> run) | Same file: `prepare_hle_irq_machine` (`18918-18952`), `test_hle_irq_round_trip` (`18954-19007`), `hle_irq_functions[]` (`20308-20321`) | exact |
| `tests/state_check.h` | test utility | transform (canonical compare/digest) | Same file: IRQ field coverage (`510-512`, `557-558`, `789-792`) | exact |
| `tests/core.cmake` | config / test registration | batch (selector list) | Same file: selector `foreach` (`434-440`) | exact |
| `tests/inventory/ci.txt` | config / test registration | batch (inventory rows) | Same file: `cpu.hle.irq` row (`128`) | exact |
| `contracts/hle-evidence.json` | config / contract | batch (checks array) | Same file: `checks` array (`19-29`) | exact |
| `contracts/hle-services.json` | contract | transform (per-service text) | Same file: `cpuset` `return` entry | exact |
| `tests/gates/test_hle_parity.py` | test / gate | batch (table validation) | Same file: `PLANNERS` (`82-85`) + `test_irq_planner_tag_fails` (`484-489`) | exact |
| `docs/profile-agb-hle.md` | docs | transform (narrative) | Same file: `## BIOS provider` (`43-56`) | exact |

**Explicitly no production change:** `src/machine.c` (power setter `5944-5955`
and boot-state clear `5972-6001` already do what is needed; CPU reset at `5843`
zeroes new `gbl_cpu_state` fields), `profiles/agb-hle.json` (policy fields
already cover waits; doc table is byte-synced by `CheckProfile.cmake`),
`tests/gates/phase41_measure.py` (no new stop reason), `cmake/CheckHleServices.cmake`
(return text is not pinned there).

## Pattern Assignments

### `src/cpu.c` (core service / HLE dispatch, request-response + event-driven)

**Analog:** same file. This phase is an in-file extension of the Phase 51 seam.

**Constants to reuse (do not re-invent)** — `src/cpu.c:11` `GBL_CPU_HALF_WIDTH 2u`,
`src/cpu.c:18` `GBL_CPU_CPSR_I`, `src/cpu.c:35` `GBL_HLE_DISPATCH_CYCLES`,
`include/gamebloke/gamebloke.h:654-655`
`GBL_HLE_BOOT_FLAG_WORD_ADDRESS` / `GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS`.

**A. Plan struct + planner enum (lines 144-150, 2532-2540)**

The existing plan is CpuSet-only and the enum is defined *after* the struct at
line 2532. C cannot use a forward-declared enum as a complete member, so the
enum must move above `gbl_hle_plan` in the same edit.

```c
/* src/cpu.c:144-150 today */
typedef struct gbl_hle_plan {
    uint32_t source_address;
    uint32_t destination_address;
    uint32_t count;
    uint8_t unit_width;
    bool fill;
} gbl_hle_plan;
```
```c
/* src/cpu.c:2532-2540 today */
typedef enum gbl_hle_planner {
    GBL_HLE_PLANNER_NONE = 0,
    GBL_HLE_PLANNER_CPUSET = 1,
    GBL_HLE_PLANNER_IRQ = 2
} gbl_hle_planner;

#define GBL_HLE_PLANNER_none GBL_HLE_PLANNER_NONE
#define GBL_HLE_PLANNER_cpuset GBL_HLE_PLANNER_CPUSET
#define GBL_HLE_PLANNER_irq GBL_HLE_PLANNER_IRQ
```

Pattern to copy: add `GBL_HLE_PLANNER_HALT/INTRWAIT/VBLANKINTRWAIT` enum values
plus the lowercase `GBL_HLE_PLANNER_<tag>` aliases, because
`gbl_cpu_hle_service_planner` token-pastes the registry tag
(`GBL_HLE_PLANNER_##tag`, line 2569). The registry tag and the enum alias must
match exactly.

**B. Registry tag lookup (lines 2562-2574) — no change needed**

```c
static gbl_hle_planner gbl_cpu_hle_service_planner(uint32_t service)
{
    gbl_hle_planner planner = GBL_HLE_PLANNER_NONE;

#define GBL_HLE_PLANNER_LOOKUP(name, kind, swi, service_mask, tag) \
    if ((uint32_t)(swi) != GBL_HLE_NO_SWI &&                       \
        service == (uint32_t)(swi)) {                              \
        planner = GBL_HLE_PLANNER_##tag;                           \
    }
    GBL_HLE_SERVICE_TABLE(GBL_HLE_PLANNER_LOOKUP)
#undef GBL_HLE_PLANNER_LOOKUP
    return planner;
}
```
This is already generic; only the registry rows change.

**C. Per-service dispatch switch (lines 2975-3013)**

```c
/* src/cpu.c:2984-3008 today */
if (service_mask != 0u &&
    (machine->hle_service_mask & service_mask) != 0u) {
    switch (gbl_cpu_hle_service_planner(service)) {
    case GBL_HLE_PLANNER_CPUSET:
        unit->kind = GBL_CPU_UNIT_HLE_SWI;
        if (!gbl_cpu_hle_plan_cpuset(machine, unit)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            return true;
        }
        if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
            !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               thumb)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    case GBL_HLE_PLANNER_NONE:
    default:
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED;
        return true;
    }
}
```
Copy the CpuSet case body verbatim for the new cases; only the planner function
name differs. Keep `GBL_HLE_PLANNER_NONE`/default as the named not-implemented
stop. The mask-0 path above it (`2981-2983`) must stay byte-identical.

**D. Planner functions (validation/named-stop pattern)**

Analog 1: CpuSet planner `2580-2660` — reads r0/r1/r2 with
`gbl_cpu_read_register(cpu, idx, unit->instruction_address, GBL_CPU_PC_READ_NORMAL)`,
sets plan fields, charges `unit->hle_internal_cycles = GBL_HLE_DISPATCH_CYCLES`,
returns `false` only on internal capacity failure.

Analog 2: IRQ entry planner `2795-2889` — the refusal pattern to copy for any
invalid state:
```c
/* src/cpu.c:2809-2813 */
if (cpu->irq_trampoline_active) {
    unit->kind = GBL_CPU_UNIT_HLE_STOP;
    unit->hle_stop_reason = GBL_CPU_STOP_HLE_IRQ_NESTED;
    return true;
}
```
For Halt and IntrWait, the planner schedules a normal sequential fetch through
the existing `gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, thumb)`
call used in the CpuSet case. The plan must not mutate machine state.

**E. Executor dispatcher (lines 5372-5453)**

The current `gbl_cpu_hle_swi_execute` body is the CpuSet executor. Copy its
signature and guard verbatim, rename the body to
`gbl_cpu_hle_swi_execute_cpuset`, and add a thin dispatcher in front:

```c
/* src/cpu.c:5372-5387 today (rename body, keep guard) */
static bool gbl_cpu_hle_swi_execute(
    gbl_machine *machine, const gbl_cpu_unit *unit,
    const gbl_machine_time_preview *time_preview)
{
    ...
    if (machine == NULL || unit == NULL || time_preview == NULL) {
        return false;
    }
    plan = &unit->hle_plan;
```
The CpuSet planner must set `plan->planner = GBL_HLE_PLANNER_CPUSET;` at its
start. That is the only allowed CpuSet source change; the rest of the body
(alignment, project read/write, open-bus chaining, cycle accounting) stays
byte-identical. The existing `cpu.hle` (95 assertions) and
`cpu.hle.determinism` suites are the regression gate.

**F. IME=1 through a data slot (not a direct assignment)**

Copy the exact helper call used for IRQ frame words (`2856-2869`):
```c
/* src/cpu.c:2856-2859 */
if (!gbl_cpu_add_data_write_slot(unit, frame_base + UINT32_C(0), 4u, r0) ||
    ...
```
For IntrWait use `gbl_cpu_add_data_write_slot(unit, UINT32_C(0x04000208), 2u, 1u)`.
Helper definition: `src/cpu.c:416-435`. Do **not** assign
`machine->interrupt_master_enable` directly: the preview comparison at
`4951-4997` (specifically `4961-4963`) includes it and will abort the run with
`GBL_RUN_REASON_INVALID_CPU_STATE`.

**G. Flag-word helpers (analog: handler-word reader, lines 2665-2674)**

```c
/* src/cpu.c:2665-2674 — copy this fixed-address IWRAM read shape */
static uint32_t gbl_cpu_hle_handler_word(const gbl_machine *machine)
{
    const size_t offset = (size_t)(GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS -
                                   UINT32_C(0x03000000));

    return (uint32_t)machine->iwram[offset] |
           ((uint32_t)machine->iwram[offset + 1u] << 8u) |
           ((uint32_t)machine->iwram[offset + 2u] << 16u) |
           ((uint32_t)machine->iwram[offset + 3u] << 24u);
}
```
Add a 16-bit reader/writer next to it, deriving the offset from
`GBL_HLE_BOOT_FLAG_WORD_ADDRESS`. For the write, copy the CpuSet executor's
non-timing lane pattern (`5442-5445`):
```c
/* src/cpu.c:5442-5445 */
(void)gbl_bus_project_write_lane(
    machine, destination + lane,
    (uint8_t)((value >> (lane * 8u)) & UINT32_C(0xFF)),
    plan->unit_width);
```
Signature: `src/bus.c:895-898`; header `include/gamebloke/gamebloke.h:1000-1002`.
Write only the low two bytes (two `GBL_CPU_HALF_WIDTH` lane writes); preserve the
upper two bytes of the 32-bit IWRAM word. The boot-state clear at
`src/machine.c:5997` and this helper must both use the same pinned constant.

**H. Wait gate in `gbl_cpu_wait_halted` (lines 5253-5358)**

Copy the pending branch and timeout result exactly:
```c
/* src/cpu.c:5261-5263 */
const uint16_t pending = (uint16_t)(machine->interrupt_flags &
                                    machine->interrupt_enable &
                                    UINT16_C(0x3FFF));
```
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
```c
/* src/cpu.c:5351-5356 */
if (target == horizon) {
    run_result->termination = GBL_RUN_TIMEOUT;
    run_result->reason = GBL_RUN_REASON_CYCLE_BUDGET;
    run_result->power_cause = GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT;
    return false;
}
```
Add the `intrwait_active` serviceability gate *inside* the `pending != 0u`
branch (RESEARCH Pattern 5) so a masked pending IRQ falls through to the existing
event/horizon advance instead of spinning without charging cycles. Do not add a
new stop reason or power cause.

**I. Completion-check placement (the ordering-critical edit)**

Anchors, in run-loop order (`src/cpu.c`):
- sentinel gate `5559-5570` (sets `asynchronous_irq = true`)
- HALTED branch `5747-5758` (`gbl_cpu_wait_halted`, `continue` on wake)
- boundary sampler `5759-5808` (plans `HLE_IRQ` when accepted)
- **insertion point: after `5808`, before `5809`**
- decode `5809-5813`
- `HLE_IRQ` executor call `6079-6091`
- `HLE_SWI` executor call `6092-6099`
- epilogue `6170-6189` (clears `irq_trampoline_active`, clears pipeline)
- preview match `6191`

```c
/* Insert between src/cpu.c:5808 and 5809. */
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
        continue;
    }
}
```
Gate rationale (all three terms are load-bearing): before the sampler would
re-halt before the handler runs; during `irq_trampoline_active` would halt
mid-handler; while `asynchronous_irq` would interfere with the sentinel
epilogue. The check charges no cycles and emits no trace record, so there is no
double charge with `wait_halted`.

### `src/hle_services.h` (registry, transform)

**Analog:** same file, lines 13-24.

```c
/* src/hle_services.h:18-24 */
#define GBL_HLE_SERVICE_TABLE(X) \
    X(cpuset, swi, 11u, GBL_HLE_SERVICE_CPUSET, cpuset) \
    X(cpufastset, swi, 12u, GBL_HLE_SERVICE_CPUFASTSET, none) \
    X(halt, swi, 2u, GBL_HLE_SERVICE_HALT, none) \
    X(intrwait, swi, 4u, GBL_HLE_SERVICE_INTRWAIT, none) \
    X(vblankintrwait, swi, 5u, GBL_HLE_SERVICE_VBLANKINTRWAIT, none) \
    X(irq, irq, GBL_HLE_NO_SWI, GBL_HLE_SERVICE_IRQ, irq)
```
Change only the three planner tags (`none` -> `halt` / `intrwait` /
`vblankintrwait`). Update the comment at `13-17` so the tag vocabulary is
accurate. Row order is not semantically required but is pinned by
`tests/gates/test_hle_parity.py` only by name, so keep the existing order.

### `include/gamebloke/gamebloke.h` (model/state, transform)

**Analog:** same file, IRQ trampoline fields at lines 764-773.

```c
/* include/gamebloke/gamebloke.h:764-773 */
    /* True between the HLE IRQ entry unit and the sentinel epilogue. Gates the
     * sentinel interception and the nested-entry refusal. */
    bool irq_trampoline_active;
    ...
    uint32_t irq_frame_base;
    uint32_t irq_return_address;
} gbl_cpu_state;
```
Add `bool intrwait_active; uint16_t intrwait_flags;` after
`irq_return_address` with a short comment stating they are set by the
IntrWait/VBlankIntrWait plan and cleared by the flag-word completion. Reset
already zeroes them: `src/machine.c:5843`
`machine->cpu = (gbl_cpu_state){ 0 };`.

### `tests/cpu_test.c` (test, request-response)

**Analog:** `prepare_hle_irq_machine` (`18918-18952`) and
`test_hle_irq_round_trip` (`18954-19007`).

Fixture shape to copy (synthetic, no BIOS bytes):
```c
/* tests/cpu_test.c:18921-18951 */
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE1A00000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) { return false; }
    if (gbl_machine_apply_hle_boot_state(machine) != GBL_TIME_STATUS_OK ||
        gbl_machine_set_hle_services(machine, GBL_HLE_SERVICE_IRQ) !=
            GBL_TIME_STATUS_OK) { return false; }
    write_word(machine->ewram, 0x00u, UINT32_C(0xE12FFF1E));
    write_word(machine->iwram, 0x7FFCu, UINT32_C(0x02000000));
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
```
For `hle.wait` the mask becomes `GBL_HLE_SERVICE_INTRWAIT |
GBL_HLE_SERVICE_VBLANKINTRWAIT | GBL_HLE_SERVICE_IRQ` (and `..._HALT` for the
Halt tests); install the synthetic handler (counter + flag-word write + IF ack)
at EWRAM `0x02000000` exactly as the IRQ fixture installs `BX LR`.

Run pattern (two-phase control of pending IRQs, `run_units` at `250-265`):
```c
/* tests/cpu_test.c:18969-18974 */
    test_case(run_units(&machine, UINT64_C(64), 3u, &result) && ...
```
Use `unit_limit` to stop after the SWI, then set `IF`/`IE` between runs, then
run the wait. `test_case` is a plain TAP helper (`52-60`).

Registration pattern:
```c
/* tests/cpu_test.c:20308-20321 */
static const cpu_test_function hle_irq_functions[] = {
    test_hle_irq_round_trip,
    ...
};
```
```c
/* tests/cpu_test.c:20387-20390 */
    CPU_TEST_GROUP("hle", 95u, hle_functions),
    CPU_TEST_GROUP("hle.irq", 52u, hle_irq_functions),
```
Add `hle_wait_functions[]` and
`CPU_TEST_GROUP("hle.wait", N, hle_wait_functions)`. `N` is the declared
assertion count and the harness fails when it differs from the actual
`test_case` count, so count carefully.

State-field coverage: add near `622-624`:
```c
/* tests/cpu_test.c:583-591 macro; 622-624 examples */
#define CHECK_CPU_FIELD(change) ... /* canonical equal + digest must both change */
        CHECK_CPU_FIELD(changed.cpu.irq_trampoline_active = true);
        CHECK_CPU_FIELD(changed.cpu.irq_frame_base = UINT32_C(0x03007F88));
        CHECK_CPU_FIELD(changed.cpu.irq_return_address = UINT32_C(0x08000004));
```
Add `CHECK_CPU_FIELD(changed.cpu.intrwait_active = true);` and
`CHECK_CPU_FIELD(changed.cpu.intrwait_flags = 1u);`.

Optional analog for a Thumb SWI entry: `prepare_thumb_stream` (`486-520`) plus
`test_hle_thumb_cpuset_copy`; not required if the wait tests use ARM encodings.

### `tests/state_check.h` (test utility, transform)

**Analog:** IRQ field coverage in the same file.

- `gbl_test_cpu_equal` (`449-524`) — append to the boolean chain at `510-512`:
```c
        left->irq_trampoline_active != right->irq_trampoline_active ||
        left->irq_frame_base != right->irq_frame_base ||
        left->irq_return_address != right->irq_return_address) {
```
Add `intrwait_active` and `intrwait_flags` comparisons.
- `gbl_test_cpu_is_direct_start` (`526-560`) — add the two fields to the
  "must be zero" predicate at `557-558`.
- `gbl_test_digest_cpu` (`721-794`) — add after the IRQ fields at `789-792`:
```c
    digest = gbl_test_digest_byte(
        digest, cpu->irq_trampoline_active ? 1u : 0u);
    digest = gbl_test_digest_u64(digest, cpu->irq_frame_base);
    digest = gbl_test_digest_u64(digest, cpu->irq_return_address);
```
Use `gbl_test_digest_byte` for the bool and `gbl_test_digest_u64` for the
`uint16_t`.

### `tests/core.cmake` (config, batch)

**Analog:** the selector `foreach` at lines 434-440.

```cmake
foreach(selector IN ITEMS ... hle hle.irq boot_state)
  gbl_add_test(
    NAME cpu.${selector}
    LABELS cpu core unit
    COMMAND $<TARGET_FILE:cpu_test> ${selector})
endforeach()
```
Add `hle.wait` to the list (after `hle.irq`). Do not add a separate
`gbl_add_test` block; the foreach is the established registration path.

### `tests/inventory/ci.txt` (config, batch)

**Analog:** line 128.

```
cpu.hle core,cpu,unit
cpu.hle.determinism core,cpu,unit
cpu.hle.irq core,cpu,unit
```
Add `cpu.hle.wait core,cpu,unit` after `cpu.hle.irq`. The inventory is sorted;
keep alphabetical order (`cpu.hle.irq` < `cpu.hle.wait`).

### `contracts/hle-evidence.json` (contract, batch)

**Analog:** the `checks` array (lines 19-29).

```json
  "checks": [
    "cpu.hle",
    "cpu.hle.determinism",
    "cpu.hle.irq",
    ...
  ]
```
Add `"cpu.hle.wait"` after `"cpu.hle.irq"`. `tests/gates/test_hle_evidence.py`
reconciles this manifest against `tests/inventory/ci.txt` in both directions
(every non-control `cpu.hle*` inventory row must be listed), so the two edits
must land together.

### `contracts/hle-services.json` (contract, transform)

**Analog:** the `cpuset` entry's `return` text.

Replace the "registered in Phase 50 but not implemented" return text for
`halt`, `intrwait`, and `vblankintrwait` with implemented behavior text, in the
same style as the existing `irq`/`cpuset` entries. Keep `evidence_ceiling`
unchanged (`secondary-source-qualified identity; specification-based semantics;
no Nintendo BIOS equivalence`) and leave `cpufastset` as not-implemented.
`cmake/CheckHleServices.cmake` validates schema/name/kind/SWI/encoding/identity/
ceiling, not the `return` prose, so no CMake pin needs editing.

### `tests/gates/test_hle_parity.py` (test/gate, batch)

**Analog:** `PLANNERS` (`82-85`) and `test_irq_planner_tag_fails` (`484-489`).

```python
# tests/gates/test_hle_parity.py:82-85
PLANNERS = {
    "cpuset": "cpuset",
    "irq": "irq",
}
```
```python
# tests/gates/test_hle_parity.py:484-489
def test_irq_planner_tag_fails(self) -> None:
    table = edit(real(HEADER), "GBL_HLE_SERVICE_IRQ, irq)",
                 "GBL_HLE_SERVICE_IRQ, none)")
    findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
    self.assertTrue(any("irq planner tag" in finding
                        for finding in findings), findings)
```
Add `"halt": "halt", "intrwait": "intrwait", "vblankintrwait":
"vblankintrwait"` to `PLANNERS`, and one wrong-tag negative control per new
planner, mirroring `test_irq_planner_tag_fails`. Keep `MASK_BITS` unchanged
(bits 2/3/4 already pinned).

### `docs/profile-agb-hle.md` (docs, transform)

**Analog:** the `## BIOS provider` section (lines 43-56).

```markdown
This profile declares `hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`
...
ARM and Thumb SWI dispatch, `hle:cpuset` copy/fill, and the `hle:irq`
trampoline are implemented under the opt-in `agb-hle` profile; the remaining
names are registered with the `swi` or `irq` kind their registry entries record.
```
Update the prose to say Halt/IntrWait/VBlankIntrWait are implemented and that
`cpufastset` is the remaining registered-but-unimplemented service. Do not change
the provider list (the six-token bound is already at the runner limit) and do not
change the IRQ trampoline non-claims. `tests/gates/phase49_evidence.py` audits
this file (it is in `DEFAULT_DOCS_PATHS`) for assertive overclaims, so keep the
text to implemented behavior and preserve the existing non-claims.

## Shared Patterns

### HLE mask gate (every service path)
**Source:** `src/cpu.c:2981-3011`
**Apply to:** the new dispatch cases and any wait executor.
Mask 0 keeps the exact no-BIOS SVC path; only a registered service with its mask
bit set may run a planner. `intrwait_active` must never be set on the mask-0 path.

### Named terminal stops
**Source:** `src/cpu.c:3005-3007`, `2809-2813`, `2931-2935`
**Apply to:** every refusal branch in the new planners.
Set `unit->kind = GBL_CPU_UNIT_HLE_STOP` and a named
`unit->hle_stop_reason`; never fall through to a default planner. This phase
adds no new stop reason.

### Decode plan / commit execute split
**Source:** `src/cpu.c:2580-2660` (plan), `5372-5453` (execute)
**Apply to:** Halt and IntrWait.
Planners read registers and schedule effects without mutating the machine;
executors mutate only at commit time. Wait-state fields are written by the
executor, never the planner.

### Time-preview consistency
**Source:** `src/cpu.c:4951-4997`, call at `6191`
**Apply to:** any machine field an executor writes.
`IME` is compared by the preview; write it via a data slot. The flag word is
IWRAM, outside the compared time state, so the direct IWRAM helper is correct.

### Test registration chain
**Source:** `tests/core.cmake:434-440`, `tests/inventory/ci.txt:128`,
`contracts/hle-evidence.json:19-29`
**Apply to:** the new `hle.wait` selector.
All three must change together, plus the `CPU_TEST_GROUP` assertion count in
`tests/cpu_test.c:20387-20390`.

## No Analog Found

Files or mechanisms with no close match (planner should use RESEARCH.md patterns):

| Item | Role | Data Flow | Reason |
|------|------|-----------|--------|
| Inline wait-completion check in the run loop (`src/cpu.c` ~5808) | core loop action | event-driven | No existing inline state check exists between the sampler and decode; the closest analog is the sentinel gate (`5559-5570`) plus the IRQ epilogue (`6170-6189`), but the ordering contract is new. Use RESEARCH Pattern 2 verbatim. |
| 16-bit flag-word IWRAM helper | utility | transform | No 16-bit fixed-address IWRAM helper exists; copy the 32-bit `gbl_cpu_hle_handler_word` shape (`2665-2674`) and the lane writer (`5442-5445`). |

## Metadata

**Analog search scope:** `src/`, `include/gamebloke/`, `tests/`, `tests/gates/`,
`contracts/`, `cmake/`, `docs/`, `profiles/`.
**Files scanned:** `src/cpu.c` (targeted sections), `src/hle_services.h`,
`src/machine.c` (reset/power/boot), `src/bus.c` (lane projector),
`include/gamebloke/gamebloke.h`, `tests/cpu_test.c` (HLE fixtures and
registration), `tests/state_check.h`, `tests/core.cmake`,
`tests/inventory/ci.txt`, `contracts/hle-services.json`,
`contracts/hle-evidence.json`, `tests/gates/test_hle_parity.py`,
`tests/gates/test_hle_evidence.py`, `tests/gates/phase49_evidence.py`,
`cmake/CheckHleServices.cmake`, `cmake/CheckProfile.cmake`,
`docs/profile-agb-hle.md`, `AGENTS.md`.
**Pattern extraction date:** 2026-12-10
