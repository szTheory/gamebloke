# Phase 53: CpuFastSet and Runner/Result/Evidence Integration - Research

**Researched:** 2026-12-10
**Domain:** GBA HLE core (C17), decode-time SWI planner/executor, runner result/evidence, owned synthetic fixtures
**Confidence:** HIGH for repository facts and integration seams; MEDIUM for CpuFastSet service semantics (secondary-source-qualified); MEDIUM for the project-selected guard/register/cycle policy.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### CpuFastSet decode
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

#### Planner and evidence
- Give `CpuFastSet` its own planner/executor; `cpuset` stays byte-identical.
- Owned synthetic service ROMs and evidence rows cover the batch in public CI,
  with a mask-0 control.
- An installed-consumer/relocation check proves the profile and claim survive
  install.
- Public CI uses only owned synthetic content — no BIOS bytes, save files, or
  private content.

#### Decided autonomously
- [Tests] Q: "How is the rounded-count overshoot tested?" → Selected: "seed the words beyond the logical destination and assert the documented overshoot write" — cheap to undo: test-only.
- [Guard] Q: "Guard on start or rounded end?" → Selected: "guard the rounded, 32-bit-wrapped source span" — cheap to undo: internal policy.
- [Evidence] Q: "New fixture or reuse?" → Selected: "one owned synthetic CpuFastSet ROM in the existing component; no new dependency" — cheap to undo: test-only.

### Claude's Discretion
- Exact refusal-code names, the evidence-row ID, and the test selector name,
  following existing conventions.

### Deferred Ideas (OUT OF SCOPE)
- LZ77, Div, Sqrt, affine BIOS services; `HALTCNT` as a writable register.
</user_constraints>

## Summary

Phase 53 has two coupled deliverables. First, `CpuFastSet` (SWI `0x0C`) must get its
own decode, planner, and executor: always 32-bit, `count = r2 & 0x1FFFFF`, fill bit
24, **no bit-26 datasize bit**, count rounded up to 8-word blocks with documented
overshoot (up to 7 words), source guard on the rounded 32-bit-wrapped span, count-0
abort, and a register policy of `r0`/`r1` advance, `r2` preserved, `r3` unspecified.
Second, the batch's evidence must be integrated end to end: an owned synthetic
service ROM, evidence rows, a public-CI gate with a mask-0 control, and an
installed-consumer/relocation check proving the profile and claim survive install.
No new dependency and no new runtime library is needed; every seam already exists in
the tree.

The closest and only analog is the CpuSet path, but it must **not** be reused for
decode: CpuSet treats bit 26 as the 16/32-bit selector, copies exactly `count`
units, and pins `r3 = 0x170`. `CpuFastSet` ignores bit 26, always uses 32-bit units,
rounds the count, and leaves `r3` unspecified. The phase's implementation pattern is
therefore: add a `GBL_HLE_PLANNER_CPUFASTSET` tag and lowercase alias; add
`gbl_cpu_hle_plan_cpufastset` and `gbl_cpu_hle_swi_execute_cpufastset`; add the
dispatch/executor switch cases; change the registry row's planner tag from `none` to
`cpufastset`; and keep the CpuSet planner/executor byte-identical behind the
dispatcher.

The evidence chain is exact and already has a working precedent from Phase 47:
`tests/fixtures/instruction_image.c` generates the ROM, `CMakeLists.txt` lists it and
passes its path to `cmake/GenerateFixtureIndex.cmake`, which emits a
`synthetic-control-*` row; `tests/gates/hle_runner.cmake` runs it through
`gamebloke-run-control` under `profiles/agb-hle.json`; `tests/core.cmake` and
`tests/inventory/ci.txt` register the selector; `contracts/hle-evidence.json` lists
the check id; and `tests/gates/runner_relocation.cmake` re-runs the HLE claim through
the installed/moved runner. Phase 53 clones that chain for `owned-hle-cpufastset.gba`
and adds a mask-0 control.

**Primary recommendation:** Implement `CpuFastSet` as a fourth SWI planner/executor
in `src/cpu.c` using the rounded-count plan, a dedicated `hle-cpufastset-guard` stop,
and a dedicated executor loop; then clone the `owned-hle-cpuset` evidence chain for
`owned-hle-cpufastset.gba`, registering `cpu.hle.cpufastset`, `hle.runner.cpufastset`,
and the relocation assertion together.

## Project Constraints (from CLAUDE.md)

`/Users/jon/projects/gamebloke/.claude/CLAUDE.md` defers to the root `AGENTS.md`. The
actionable directives that constrain this phase:

- **Rights:** Do not put commercial ROMs, Nintendo BIOS bytes, private saves,
  credentials, or unlicensed test content in source control or public CI. A matching
  hash proves identity, not redistribution rights.
- **Owned synthetic content only in public CI:** the phase's ROM and evidence must be
  generated by project-authored code (`tests/fixtures/instruction_image.c`), never a
  BIOS or game dump.
- **Determinism:** Keep deterministic machine behavior separate from host clocks,
  files, input discovery, and presentation. Use deterministic, timed input and fresh
  machine state; assert semantic guest behavior alongside byte-level output.
- **One canonical local lane:** `cmake --workflow --preset ci` is the canonical local
  command aligned with the fast required CI path.
- **Verification:** Target zero owner UAT for machine-checkable behavior; add CI work
  only for a distinct recurring failure class; keep missing and skipped checks
  visible.
- **Evidence honesty:** Describe accuracy/compatibility by exact machine, profile,
  fixture, and test evidence; a matching hash or agreement with another emulator does
  not establish hardware accuracy.
- **CI timeouts:** calibrate to about 1.5x the observed maximum from hosted history;
  never add retry-on-test-failure.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-21 | `CpuFastSet` uses its own decode: 32-bit units, `count = r2 & 0x1FFFFF`, fill bit 24, no bit-26, count rounded up to 8-word blocks with documented overshoot, source guard on the rounded 32-bit-wrapped span, and count 0 aborts; register effects follow the recorded policy. | Sections **CpuFastSet decode contract**, **Planner/executor placement**, and **Common Pitfalls 1-3**. |
| HLE-22 | Owned synthetic service ROMs and evidence rows cover the batch in public CI; an installed-consumer/relocation check proves the profile and claim survive install; public CI uses only owned synthetic content. | Sections **Evidence registration chain**, **Installed-consumer/relocation check**, and **Validation Architecture**. |

</phase_requirements>

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| CpuFastSet decode, guard, rounding, register policy | CPU / HLE core (`src/cpu.c`) | — | The decode is a guest-visible contract; it belongs with the existing plan-at-decode / execute-at-commit seam. |
| Service registration and planner tag | Closed registry (`src/hle_services.h`) + contract (`contracts/hle-services.json`) | Parity gate (`tests/gates/test_hle_parity.py`) | The registry is the single authority; the C table mirrors it and the gate pins equality. |
| Owned synthetic ROM bytes | Fixture generator (`tests/fixtures/instruction_image.c`) | Fixture index (`cmake/GenerateFixtureIndex.cmake`) | Bytes are generated, not committed; the index attaches build-only synthetic metadata. |
| Runner evidence / claim | Runner (`runner/run.c`, `runner/result.c`) | `tests/gates/hle_runner.cmake` | The runner serializes `claim.bios_provider` and the mailbox PASS; the gate asserts them. |
| Installed-consumer/relocation proof | Install/relocation gate (`tests/gates/runner_relocation.cmake`) | CI (`tests/core.cmake`, `tests/inventory/ci.txt`) | The relocated runner re-runs the owned ROM under the installed `agb-hle` profile and asserts the same claim. |
| Evidence manifest | `contracts/hle-evidence.json` | `tests/gates/test_hle_evidence.py` | The manifest is the public authority; the gate reconciles it against `tests/inventory/ci.txt` both ways. |

## Standard Stack

### Core

| Library / Tool | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| C17 + CMake | CMake `3.25` | Core, runner, gates | Existing project toolchain; no change. |
| CTest | bundled with CMake | Selector/gate execution | Existing registration via `gbl_add_test`. |
| Python 3 | `3.8+` standard library | Hermetic Python gates | Existing `gates.hle.parity.unit`, `gates.hle.evidence.unit`. |
| In-repo TAP `cpu_test` | n/a | CPU unit selectors | Existing `hle`, `hle.irq`, `hle.wait` groups. |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `gamebloke-run-control` | build target | Runs owned ROMs under a profile | Runner/evidence gate and relocation gate. |
| `gbl_instruction_image` | build target | Generates owned ROMs | `owned-hle-cpuset.gba` precedent; clone for cpufastset. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New `owned-hle-cpufastset.gba` fixture | Reuse `owned-hle-cpuset.gba` | Reusing would not exercise SWI `0x0C`; the phase requires a distinct service ROM. |
| Dedicated executor loop | Call the CpuSet executor with a crafted plan | The context requires `cpuset` byte-identical; a shared loop risks changing CpuSet behavior. Duplicate the small loop. |
| New manifest `fixtures` array | Keep the single `fixture` object and add check ids | Keeping the object is minimal and consistent with Phase 52; extend only if explicit per-ROM artifact coverage is required. |

**Installation:** None. No package is added.

**Version verification:** No new package. The phase uses only existing repo targets and
the C17/CMake/Python stack already pinned by the tree.

## Package Legitimacy Audit

**Not applicable.** This phase installs no external package. The only new artifact is
a build-generated ROM from the project's own `tests/fixtures/instruction_image.c`
(`LicenseRef-Gamebloke-Synthetic-Control`), which is owned synthetic content.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
Guest ARM SWI EF0C0000 / Thumb DF0C
        |
        v
gbl_cpu_dispatch_swi (decode)
  mask == 0? --> GBL_EXCEPTION_SWI (unchanged no-BIOS path)
  mask bit set? --no--> unsupported-hle-swi stop
        |
        v
gbl_cpu_hle_service_planner(service)  [registry token-paste]
        |
        v
gbl_cpu_hle_plan_cpufastset  (decode/guard/round/cycle/register effects)
   count == 0? ---------> terminal guard stop (writes nothing)
   source span (rounded, wrapped) below 0x02000000? --> terminal guard stop
   else: plan.count = rounded, plan.unit_width = 4, plan.fill = bit24,
         charge dispatch + rounded*2, schedule r0/r1 advance (r2 preserved)
        |
        v
gbl_cpu_hle_swi_execute  (commit dispatcher)
        |
        v
gbl_cpu_hle_swi_execute_cpufastset
   copy: read 8-word blocks from source, write 8-word blocks to destination
   fill: read one word, replicate across rounded count
        |
        v
gbl_bus_project_read / gbl_bus_project_write_lane  (normal bus projection)
        |
        v
runner result: status/reason/claim.bios_provider/semantic mailbox
        |
        v
CI: hle.runner.cpufastset + runner.relocation + gates.hle.{parity,evidence}
```

### Recommended Project Structure

```
src/
├── cpu.c                 # planner enum, plan struct, cpufastset plan/executor,
│                         # dispatch/executor switch cases, guard stop commit
├── hle_services.h        # registry row tag: none -> cpufastset
include/gamebloke/
├── gamebloke.h           # new stop reason + mask bit already exists
runner/
├── run.c                 # new stop-reason token: hle-cpufastset-guard
tests/
├── cpu_test.c            # hle.cpufastset selector + tests; remove named-stop test
├── runner_test.c         # update EF0C0000 stop expectation; add guard token
├── fixtures/instruction_image.c  # make_hle_cpufastset_image + emit ROM
├── gates/hle_runner.cmake        # existing cpuset gate (extend or clone)
├── gates/runner_relocation.cmake # installed HLE claim (add cpufastset run)
├── core.cmake            # selectors + hle.runner.cpufastset
├── ci_gates.cmake        # unchanged (no new Python gate)
├── inventory/ci.txt      # new sorted rows
contracts/
├── hle-services.json     # cpufastset return/parameters/guard text
├── hle-evidence.json     # new check ids
cmake/
├── GenerateFixtureIndex.cmake    # synthetic-control-hle-cpufastset row
docs/
├── profile-agb-hle.md    # cpufastset now implemented; keep non-claims
├── evidence-contract.md  # mention cpufastset alongside cpuset
```

### Pattern 1: Plan at decode, execute at commit

**What:** The planner reads `r0/r1/r2`, decides the guard/rounding/cycle/register
policy, and schedules effects; the executor mutates memory only at commit time.

**When to use:** Every HLE SWI. The CpuFastSet planner must not write memory; the
executor must not re-decode.

**Example (verbatim CpuSet plan anchor):**
```c
/* src/cpu.c:2595-2621 */
static bool gbl_cpu_hle_plan_cpuset(gbl_machine *machine,
                                    gbl_cpu_unit *unit)
{
    ...
    plan->planner = GBL_HLE_PLANNER_CPUSET;
    ...
    const uint32_t count = control & GBL_HLE_CPUSET_COUNT_MASK;
    const bool fill = (control & GBL_HLE_CPUSET_FILL_BIT) != 0u;
    const bool width32 = (control & GBL_HLE_CPUSET_WIDTH32_BIT) != 0u;
```

### Pattern 2: Per-service dispatch switch

**What:** `gbl_cpu_dispatch_swi` switches on the registry planner tag; each case
schedules a sequential fetch, and `none` takes a named terminal stop.

**When to use:** Add a `GBL_HLE_PLANNER_CPUFASTSET` case mirroring the CpuSet case.

**Example (verbatim):**
```c
/* src/cpu.c:3084-3100 */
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
```

### Pattern 3: Commit-time executor dispatcher

**What:** `gbl_cpu_hle_swi_execute` routes on `unit->hle_plan.planner`; the CpuSet
body stays unchanged behind it.

**Example (verbatim):**
```c
/* src/cpu.c:5662-5674 */
    switch (unit->hle_plan.planner) {
    case GBL_HLE_PLANNER_CPUSET:
        return gbl_cpu_hle_swi_execute_cpuset(machine, unit, time_preview);
    case GBL_HLE_PLANNER_HALT:
        return gbl_cpu_hle_swi_execute_halt(machine);
    case GBL_HLE_PLANNER_INTRWAIT:
    case GBL_HLE_PLANNER_VBLANKINTRWAIT:
        return gbl_cpu_hle_swi_execute_intrwait(machine, unit);
    case GBL_HLE_PLANNER_NONE:
    case GBL_HLE_PLANNER_IRQ:
    default:
        return false;
    }
```

### Pattern 4: Guard as a named terminal stop

**What:** A guard refusal converts the unit to `GBL_CPU_UNIT_HLE_STOP`, sets a named
`hle_stop_reason`, writes nothing, and (for CpuSet) sets `Z`. The run loop commits
the status effect for the CpuSet guard specifically.

**Example (verbatim):**
```c
/* src/cpu.c:2639-2645 */
        if (source < GBL_HLE_CPUSET_GUARD_BASE ||
            source_end < GBL_HLE_CPUSET_GUARD_BASE) {
            unit->kind = GBL_CPU_UNIT_HLE_STOP;
            unit->hle_stop_reason = GBL_CPU_STOP_HLE_CPUSET_GUARD;
            return gbl_cpu_add_status_effect(unit, GBL_CPU_CPSR_Z,
                                             GBL_CPU_CPSR_Z);
        }
```
```c
/* src/cpu.c:6080-6085 */
            if (unit.kind == GBL_CPU_UNIT_HLE_STOP &&
                unit.hle_stop_reason == GBL_CPU_STOP_HLE_CPUSET_GUARD) {
                gbl_cpu_commit_effects(&machine->cpu, &unit);
            }
```

### Anti-Patterns to Avoid

- **Reusing the CpuSet decode:** bit 26 is not a datasize bit for CpuFastSet; unit
  width is always 32-bit, and the count rounds. Reusing it produces wrong memory
  effects.
- **Iterating `count` instead of the rounded count:** the documented behavior writes
  the full 8-word blocks, overshooting up to 7 words.
- **Guarding the unrounded span:** the routine reads the rounded span in copy mode,
  so the guard must evaluate the rounded, 32-bit-wrapped end.
- **Pinning `r3`:** the recorded policy says `r3` is unspecified; do not reuse
  CpuSet's `0x170`.
- **Synthesizing a BIOS read or vector:** the guard stops before any read; no BIOS
  bytes are executed.
- **Changing the CpuSet executor body:** the context requires it byte-identical; the
  existing `cpu.hle` (95 assertions) is the regression gate.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Bus memory reads/writes | A direct `memcpy` or raw IWRAM pointer write | `gbl_bus_project_read` / `gbl_bus_project_write_lane` | Region mapping, I/O no-op policy, open-bus chaining, and alignment are already handled. |
| Register effects | Direct `cpu->r0_7[...]` mutation | `gbl_cpu_add_literal_register_effect` | Effects commit through the normal path and are compared by the time preview. |
| Status effects | Direct `cpu->cpsr` mutation | `gbl_cpu_add_status_effect` | Same commit/preview discipline. |
| ROM generation | Commit a binary `.gba` | `tests/fixtures/instruction_image.c` | Owned synthetic content, reproducible bytes, build-only, no redistribution. |
| Fixture metadata | Hand-edit a generated index | `cmake/GenerateFixtureIndex.cmake` control row | The index is generated and digest-checked. |
| Evidence reconciliation | Ad-hoc grep in CI | `tests/gates/test_hle_evidence.py` | It reconciles the manifest and inventory both directions. |
| Parity check | A new hand-written check | `tests/gates/test_hle_parity.py` | It already pins name/kind/SWI/mask/planner against the contract. |

**Key insight:** The repository already has a complete, gated evidence pipeline for
`cpuset`. Phase 53's job is to clone the pipeline for one more service, not to invent
a second one.

## Runtime State Inventory

> Not a rename/refactor/migration phase. No stored data, live service config, OS
> registration, secrets, or build artifacts embed a renamed string. This section is
> intentionally omitted from the plan's action list.

## CpuFastSet Decode Contract (the load-bearing detail)

### Documented semantics (secondary-source-qualified)

`[CITED: https://retrointernals.github.io/gba-bios-reference/swi_0C_CpuFastSet/]`
and `[CITED: https://problemkaputt.de/gbatek-bios-memory-copy.htm]`:

| Register | Meaning |
|----------|---------|
| `r0` | source address (word-aligned); the fixed word in fill mode |
| `r1` | destination address (word-aligned) |
| `r2` bits 0-20 | word count (`0x001FFFFF`) |
| `r2` bit 24 | `0` copy / `1` fill |
| `r2` bit 26 | **not** a datasize bit; unit size is always 32-bit |

- Operation is 32-byte blocks (`LDMIA`/`STMIA`, eight words). Fill loads one word and
  replicates it.
- GBA **rounds the count up to a multiple of 8 words**; a count of 12 writes exactly
  16 words. Copy reads up to 7 words past the source; both modes may overwrite up to
  7 words past the requested destination.
- Count 0 is "aborted by the guard, nothing written". A source below `0x02000000` is
  aborted by the guard (BIOS-region protection), destination untouched.
- Register effects (hardware audit): `r0`/`r1` advance past their end addresses,
  `r2` preserved at the caller level, `r3` garbage/unspecified, `r4-r12/r13/CPSR`
  bit-identical. Do not treat the observed garbage as specified.

`[CITED: .planning/research/v15.0-first-visible-session/FEATURES.md:278-333]`
carries the same contract and the anti-feature of reusing CpuSet's bit-26 decode.

### Project implementation values

Relevant existing constants (verbatim):

```c
/* src/cpu.c:35-51 */
#define GBL_HLE_DISPATCH_CYCLES UINT64_C(4)
#define GBL_HLE_CYCLES_PER_HALFWORD UINT64_C(1)
#define GBL_HLE_CYCLES_PER_WORD UINT64_C(2)

/* CpuSet control word ... */
#define GBL_HLE_CPUSET_COUNT_MASK UINT32_C(0x001FFFFF)
#define GBL_HLE_CPUSET_FILL_BIT UINT32_C(0x01000000)
#define GBL_HLE_CPUSET_WIDTH32_BIT UINT32_C(0x04000000)

/* The BIOS/unused region lies below 0x02000000 ... */
#define GBL_HLE_CPUSET_GUARD_BASE UINT32_C(0x02000000)

/* Documented register effect: a successful CpuSet leaves r3 at 0x170. */
#define GBL_HLE_CPUSET_R3_RESULT UINT32_C(0x170)
```
`[VERIFIED: src/cpu.c:35-51]`

**Recommended plan values (project-selected):**

- `count = r2 & 0x001FFFFF`; `fill = (r2 & 0x01000000) != 0`; bit 26 and all other
  bits ignored; `unit_width = 4` always.
- `rounded = (count + 7u) & ~UINT32_C(7)` (max `0x200000` words = 8 MB span).
- Guard span: `source_span = fill ? 4u : rounded * 4u`;
  `source_end = source + source_span` (uint32 wrap); stop if
  `source < 0x02000000 || source_end < 0x02000000`.
- Count 0: abort. **Recommended mechanism:** a named terminal stop with
  `GBL_CPU_STOP_HLE_CPUFASTSET_GUARD` (or a distinct count-zero reason), writing
  nothing. This matches the BIOS Reference's "aborted by the guard" wording and the
  project's "named terminal stops; the guard writes nothing on refusal" pattern.
  A continuing no-op (like CpuSet count 0) is the hardware-faithful alternative; the
  planner must record which reading it implements.
- Cycle charge on success: `GBL_HLE_DISPATCH_CYCLES + rounded * GBL_HLE_CYCLES_PER_WORD`
  (`4 + 2 * rounded`). On a guard/count-0 stop, charge 0 (the CpuSet guard does not
  reach the charge line; its test asserts `result.cycles == 0u`).
- Register effects on success: copy `r0 = source + rounded*4`, `r1 = destination +
  rounded*4`; fill `r0 = source + 4`, `r1 = destination + rounded*4`; `r2` preserved
  (no effect); `r3` unspecified (emit no effect, or a documented project-selected
  value — do not reuse `0x170`).
- Status effects on success: none (caller flags preserved). On the guard stop, setting
  `Z` is project-selected; if chosen, extend the run-loop guard commit condition.

### Overshoot interaction with the guard and writes

The guard runs on the **rounded** span before any read. Therefore a source whose
rounded read would enter the BIOS/unused region is refused even when the logical
count would not. Once the guard passes, the executor iterates `rounded` words, so the
destination write and (in copy mode) the source read both extend to the rounded end.
The bus projector decides what a destination overshoot into I/O/unmapped/BIOS space
does (it no-ops per the existing CpuSet behavior); document that the overshoot is the
documented GBA behavior, not a bug.

## Planner / Executor Placement (exact code paths)

### Registry and enum

- `src/hle_services.h:18-24` — the row is
  `X(cpufastset, swi, 12u, GBL_HLE_SERVICE_CPUFASTSET, none)`. Change only the tag to
  `cpufastset` and update the comment vocabulary.
  `[VERIFIED: src/hle_services.h:18-24]`
- `src/cpu.c:146-160` — planner enum; add
  `GBL_HLE_PLANNER_CPUFASTSET = 6` and `#define GBL_HLE_PLANNER_cpufastset
  GBL_HLE_PLANNER_CPUFASTSET`. The token-paste lookup at `src/cpu.c:2577-2588` is
  generic and needs no change. `[VERIFIED: src/cpu.c:146-160]`
- `src/cpu.c:165-179` — `gbl_hle_plan`; reuse `source_address`, `destination_address`,
  `count` (store the **rounded** count), `unit_width` (4), `fill`. Optionally add a
  `requested_count` field for evidence; not required.
  `[VERIFIED: src/cpu.c:165-179]`

### Planner

Add `gbl_cpu_hle_plan_cpufastset` next to `gbl_cpu_hle_plan_cpuset`
(`src/cpu.c:2595-2676`). Read `r0/r1/r2` with
`gbl_cpu_read_register(cpu, idx, unit->instruction_address, GBL_CPU_PC_READ_NORMAL)`.
Set `plan->planner = GBL_HLE_PLANNER_CPUFASTSET`. Do not mutate the machine. On
success set `unit->hle_internal_cycles` and add `r0`/`r1` literal register effects.
On a guard/count-0 refusal set `unit->kind = GBL_CPU_UNIT_HLE_STOP` and the named
reason; add a `Z` status effect only if that policy is chosen.

### Dispatch switch

Add a `case GBL_HLE_PLANNER_CPUFASTSET:` to `gbl_cpu_dispatch_swi`
(`src/cpu.c:3086-3150`) mirroring the CpuSet case: set
`unit->kind = GBL_CPU_UNIT_HLE_SWI`, call the planner, and schedule the sequential
fetch only when the unit is still `HLE_SWI`. `[VERIFIED: src/cpu.c:3084-3150]`

### Executor

Add `gbl_cpu_hle_swi_execute_cpufastset` next to the CpuSet executor
(`src/cpu.c:5529-5610`) and a `case GBL_HLE_PLANNER_CPUFASTSET:` in
`gbl_cpu_hle_swi_execute` (`src/cpu.c:5662-5674`). Copy the CpuSet loop shape:
`align_mask = unit_width - 1`, `source_base`, `destination_base`, `open_bus`; a fill
reads one word via `gbl_bus_project_read`; the loop iterates `plan->count` (rounded)
and writes each lane via `gbl_bus_project_write_lane`; set `machine->open_bus =
open_bus`. Keep the CpuSet executor body untouched.

### Stop reason and token

- Add `GBL_CPU_STOP_HLE_CPUFASTSET_GUARD` to `gbl_cpu_stop_reason`
  (`include/gamebloke/gamebloke.h:616-626`) and to the `GBL_RUN_REASON_GUEST_STOP`
  case in `gbl_cpu_stop_result` (`src/cpu.c:4760-4770`).
- Add the token in `runner/run.c:1984-1989` next to `hle-cpuset-guard`, e.g.
  `name = "hle-cpufastset-guard";`.
- If the guard sets `Z`, extend the run-loop condition at `src/cpu.c:6080-6085` to
  also commit effects for `GBL_CPU_STOP_HLE_CPUFASTSET_GUARD`.
  `[VERIFIED: include/gamebloke/gamebloke.h:616-626; src/cpu.c:4760-4770; runner/run.c:1984-1989]`

## Evidence Registration Chain (exact, end to end)

The working `owned-hle-cpuset.gba` precedent is the template. Phase 53 clones it for
`owned-hle-cpufastset.gba`.

1. **Fixture generator** — `tests/fixtures/instruction_image.c`:
   add `make_hle_cpufastset_image()` (ARM-only, entry branch to `0x138`, five-word
   mailbox at `0xC0`, eight-word source data at `0x1B8` or a new offset, in-guest
   verification of the copied/filled words, PASS mailbox with a new `case_id`, e.g.
   `4802`) and emit `owned-hle-cpufastset.gba` in `generate_all`
   (analog `tests/fixtures/instruction_image.c:603-674, 752-757`).
   `[VERIFIED: tests/fixtures/instruction_image.c:603-674, 752-757]`
2. **Build + index inputs** — `CMakeLists.txt`: add `owned-hle-cpufastset.gba` to
   `GBL_OWNED_FIXTURE_NAMES` (`CMakeLists.txt:409-425`) and pass
   `-DGBL_CONTROL_HLE_CPUFASTSET_IMAGE=${GBL_FIXTURE_DIR}/owned-hle-cpufastset.gba`
   in `GBL_FIXTURE_INDEX_COMMAND` (`CMakeLists.txt:571-593`).
   `[VERIFIED: CMakeLists.txt:409-425, 571-593]`
3. **Control index** — `cmake/GenerateFixtureIndex.cmake`: detect the new variable
   (analog lines 67-73), append `synthetic-control-hle-cpufastset` to `control_ids`
   (analog 216-218), add a branch setting `control_image`/`control_source_path`
   (analog 302-305), and add the pair to `control_checks` (analog 484-487). The
   default synthetic license row applies.
   `[VERIFIED: cmake/GenerateFixtureIndex.cmake:67-73, 216-218, 302-305, 484-487]`
4. **Runner gate** — `tests/gates/hle_runner.cmake` (or a new
   `tests/gates/hle_runner_cpufastset.cmake`): run
   `gamebloke-run-control --rom <owned-hle-cpufastset.gba> --fixture
   synthetic-control-hle-cpufastset --cycles 1000 --profile <agb-hle.json>`, assert
   `status=PASS`, `reason=guest-mailbox-pass`, `claim.bios_provider` equals the full
   list, `semantic.state=pass`, `semantic.case_id=<new id>`; add a **mask-0 control**
   (same ROM, no profile) asserting `GUEST_STOP`/`no-bios-swi`; optionally a guard
   control asserting `hle-cpufastset-guard`.
   `[VERIFIED: tests/gates/hle_runner.cmake:17-19, 74-83, 125-133]`
5. **Test registration** — `tests/core.cmake`: add `hle.cpufastset` to the CPU
   selector `foreach` (`tests/core.cmake:434-441`) and a `gbl_add_test(NAME
   hle.runner.cpufastset ...)` next to `hle.runner.cpuset`
   (`tests/core.cmake:110-115`).
   `[VERIFIED: tests/core.cmake:434-441, 110-115]`
6. **CI inventory** — `tests/inventory/ci.txt`: add sorted rows
   `cpu.hle.cpufastset core,cpu,unit` (after `cpu.hle`) and
   `hle.runner.cpufastset gate,hle,integration,runner` (before `hle.runner.cpuset`).
   `InventoryCompare.cmake` rejects an unsorted file.
   `[VERIFIED: tests/inventory/ci.txt:126-129, 1012; cmake/InventoryCompare.cmake:5-30]`
7. **Evidence manifest** — `contracts/hle-evidence.json`: add
   `"cpu.hle.cpufastset"` and `"hle.runner.cpufastset"` to `checks`. The evidence
   gate reconciles forward (manifest → `ci.txt`) and reverse (every non-control
   `cpu.hle*`/`hle.*`/`gates.hle.*` CI row → manifest) in both directions.
   `[VERIFIED: contracts/hle-evidence.json; tests/gates/test_hle_evidence.py:1-40, 155-200]`
8. **Installed-consumer/relocation** — `tests/gates/runner_relocation.cmake`
   `gbl_check_relocation_hle` (lines 443-481) currently runs `owned-hle-cpuset.gba`
   through the moved runner and asserts `GUEST_STOP`/`unregistered-content`, the full
   provider, `semantic.state=pass`, and `case_id=4801`. Add a second run of
   `owned-hle-cpufastset.gba` asserting the same provider and the new case id.
   `[VERIFIED: tests/gates/runner_relocation.cmake:443-481]`

**Registration-location note:** the phase brief names `tests/gates.cmake`, but the
actual registrations are split: `hle.runner.cpuset` is registered in
`tests/core.cmake:110-115`; the Python `gates.hle.parity.unit` and
`gates.hle.evidence.unit` are registered in `tests/ci_gates.cmake:83-94`; and
`tests/gates.cmake` holds the hygiene/signature/manifest gates. Add the new runner
gate in `tests/core.cmake` (next to `hle.runner.cpuset`) and do not create a new
Python gate.

### Fixture-object decision

The manifest's `fixture` object currently pins `generator =
tests/fixtures/instruction_image.c` and `artifact = generated/fixtures/owned-hle-cpuset.gba`
and the gate's `EXPECTED_FIXTURE_ARTIFACT` matches. Because both ROMs come from the
same generator, adding the check ids is sufficient for the gate. If the planner wants
the manifest to name both artifacts, it must extend the manifest schema (a `fixtures`
array) and update `tests/gates/test_hle_evidence.py`; that is a deliberate schema
change, not a side effect. Recommended: keep the single `fixture` object and add the
check ids, consistent with Phase 52's `cpu.hle.wait` addition.

## Gate and contract edits that will break if missed

- `tests/gates/test_hle_parity.py:82-88` `PLANNERS` must add
  `"cpufastset": "cpufastset"`; `test_wrong_planner_fails` (`:516-521`) edits
  `"GBL_HLE_SERVICE_CPUFASTSET, none)"`, which no longer exists after the registry
  change — update it to edit the new tag to a wrong one.
  `[VERIFIED: tests/gates/test_hle_parity.py:70-89, 516-521]`
- `tests/runner_test.c:272-281` expects `EF0C0000` under `hle:cpufastset` to stop
  `hle-service-not-implemented`. With the service implemented, update or replace
  this case (count 0 is the likely trigger; assert the new guard reason if the
  terminal-stop policy is chosen). `[VERIFIED: tests/runner_test.c:272-281]`
- `tests/cpu_test.c:18161-18209` `test_hle_cpufastset_named_stop` asserts the
  not-implemented stop and no CpuSet effect. Replace it with real behavior tests and
  update the `hle_functions` group assertion count (`tests/cpu_test.c:20862`
  currently `CPU_TEST_GROUP("hle", 95u, hle_functions)`).
  `[VERIFIED: tests/cpu_test.c:18161-18209, 20862]`
- `contracts/hle-services.json` cpufastset `return` text says "registered in Phase 50
  but not implemented"; replace it with the implemented behavior. `CheckHleServices`
  validates schema/name/kind/SWI/encoding/identity/ceiling, not the return prose, so
  no CMake pin changes. `[VERIFIED: contracts/hle-services.json; cmake/CheckHleServices.cmake:49-57]`
- `docs/profile-agb-hle.md:45-56` says "cpufastset is the remaining
  registered-but-unimplemented service". Update the narrative to implemented
  behavior and keep the non-claims; the pinned `hle.services` sentence at line 92
  must stay exactly `... list names \`cpuset\`, \`cpufastset\`, \`halt\`,
  \`intrwait\`, \`vblankintrwait\`, \`irq\`.` `[VERIFIED: docs/profile-agb-hle.md:45-56, 92]`
- `docs/evidence-contract.md:484-488` mentions "`cpuset` copy/fill"; update it to
  mention cpufastset alongside cpuset to keep the evidence narrative honest. It is
  audited for overclaims by `tests/gates/phase49_evidence.py` (in
  `DEFAULT_DOCS_PATHS`). `[VERIFIED: docs/evidence-contract.md:474-490; tests/gates/phase49_evidence.py:28-32]`

## Common Pitfalls

### Pitfall 1: Reusing CpuSet's bit-26 decode
**What goes wrong:** `CpuFastSet` treats bit 26 as 16/32-bit and copies exactly
`count` units.
**Why it happens:** The CpuSet planner is the nearest analog and already decodes
`r2`.
**How to avoid:** Give CpuFastSet its own planner; set `unit_width = 4` always and
ignore bit 26.
**Warning signs:** A 16-bit transfer under SWI `0x0C`; destination bytes not matching
the 32-bit word pattern.

### Pitfall 2: Iterating `count` instead of the rounded count
**What goes wrong:** Count 12 writes 12 words instead of 16; the overshoot and the
rounded guard are not exercised.
**How to avoid:** `rounded = (count + 7) & ~7`; store `rounded` in `plan->count` and
iterate it; charge cycles on `rounded`.
**Warning signs:** `count % 8 != 0` tests show no extra writes.

### Pitfall 3: Guarding the unrounded span
**What goes wrong:** A source near `0x02000000` passes the guard but the rounded read
enters the BIOS/unused region.
**How to avoid:** Evaluate the guard on `source + (fill ? 4 : rounded*4)` with
uint32 wrap.
**Warning signs:** A wrapped-end test (`source` high, rounded end below
`0x02000000`) does not stop.

### Pitfall 4: Pinning `r3`
**What goes wrong:** The service contract claims `r3 = 0x170` (CpuSet's documented
effect) when the recorded policy says `r3` is unspecified.
**How to avoid:** Emit no `r3` effect, or a documented project-selected value; never
reuse `GBL_HLE_CPUSET_R3_RESULT`.
**Warning signs:** The parity gate's `r3` check or a new contract assertion fails.

### Pitfall 5: Changing the CpuSet executor
**What goes wrong:** Refactoring the CpuSet loop to share code changes its byte
output.
**How to avoid:** Duplicate the loop in a new executor; run `cpu.hle`,
`cpu.hle.irq`, `cpu.hle.determinism` as the regression gate.
**Warning signs:** `cpu.hle` assertion count or destination digest changes.

### Pitfall 6: Forgetting the parity/evidence gates
**What goes wrong:** The registry tag change breaks `gates.hle.parity.unit`; the new
check ids break `gates.hle.evidence.unit` if not added together.
**How to avoid:** Change the registry row, `PLANNERS`, the negative control, the CI
inventory, and the evidence manifest in the same change.
**Warning signs:** `table: cpufastset planner tag is 'cpufastset', expected 'none'`
or `manifest: ci HLE check missing from manifest`.

### Pitfall 7: Non-deterministic or unowned ROM content
**What goes wrong:** A committed binary or external dump enters public CI.
**How to avoid:** Generate the ROM from `tests/fixtures/instruction_image.c`; the
control row is `LicenseRef-Gamebloke-Synthetic-Control`.
**Warning signs:** A binary file in the diff; a fixture manifest row with unknown
provenance.

## Code Examples

### CpuFastSet plan skeleton (recommended shape)
```c
/* New in src/cpu.c, beside gbl_cpu_hle_plan_cpuset. */
static bool gbl_cpu_hle_plan_cpufastset(gbl_machine *machine,
                                        gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;
    const uint32_t source = gbl_cpu_read_register(
        cpu, 0u, unit->instruction_address, GBL_CPU_PC_READ_NORMAL);
    const uint32_t destination = gbl_cpu_read_register(
        cpu, 1u, unit->instruction_address, GBL_CPU_PC_READ_NORMAL);
    const uint32_t control = gbl_cpu_read_register(
        cpu, 2u, unit->instruction_address, GBL_CPU_PC_READ_NORMAL);
    const uint32_t count = control & GBL_HLE_CPUFASTSET_COUNT_MASK;
    const bool fill = (control & GBL_HLE_CPUFASTSET_FILL_BIT) != 0u;
    const uint32_t rounded = (count + UINT32_C(7)) & ~UINT32_C(7);
    const uint32_t span = fill ? UINT32_C(4) : rounded * UINT32_C(4);
    const uint32_t source_end = source + span;

    plan->planner = GBL_HLE_PLANNER_CPUFASTSET;
    plan->source_address = source;
    plan->destination_address = destination;
    plan->count = rounded;
    plan->unit_width = (uint8_t)GBL_CPU_WORD_WIDTH;
    plan->fill = fill;

    if (count == 0u || source < GBL_HLE_CPUFASTSET_GUARD_BASE ||
        source_end < GBL_HLE_CPUFASTSET_GUARD_BASE) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_CPUFASTSET_GUARD;
        return true; /* no memory/register write */
    }
    unit->hle_internal_cycles =
        GBL_HLE_DISPATCH_CYCLES +
        (uint64_t)rounded * GBL_HLE_CYCLES_PER_WORD;
    if (!gbl_cpu_add_literal_register_effect(
            unit, 0u, cpu->cpsr,
            source + (fill ? UINT32_C(4) : rounded * UINT32_C(4))) ||
        !gbl_cpu_add_literal_register_effect(
            unit, 1u, cpu->cpsr, destination + rounded * UINT32_C(4))) {
        return false;
    }
    return true;
}
```

### Executor skeleton (recommended shape)
```c
/* New in src/cpu.c; mirrors gbl_cpu_hle_swi_execute_cpuset. */
static bool gbl_cpu_hle_swi_execute_cpufastset(
    gbl_machine *machine, const gbl_cpu_unit *unit,
    const gbl_machine_time_preview *time_preview)
{
    const gbl_hle_plan *plan = &unit->hle_plan;
    uint32_t source_base = plan->source_address & ~UINT32_C(3);
    uint32_t destination_base = plan->destination_address & ~UINT32_C(3);
    uint32_t open_bus = machine->open_bus;
    uint32_t fixed = 0u;
    uint32_t index;

    if (plan->count == 0u) { return true; }
    if (plan->fill) {
        gbl_bus_result r;
        uint32_t next;
        if (!gbl_bus_project_read(machine, time_preview, source_base, 4u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_ROLE_DATA, open_bus, &r, &next) ||
            r.status != GBL_BUS_STATUS_OK) { return false; }
        fixed = r.value;
        open_bus = next;
    }
    for (index = 0u; index < plan->count; ++index) {
        uint32_t value;
        uint32_t destination = destination_base + index * UINT32_C(4);
        uint32_t lane;
        if (plan->fill) {
            value = fixed;
        } else {
            gbl_bus_result r;
            uint32_t next;
            if (!gbl_bus_project_read(
                    machine, time_preview,
                    source_base + index * UINT32_C(4), 4u,
                    GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_ROLE_DATA,
                    open_bus, &r, &next) ||
                r.status != GBL_BUS_STATUS_OK) { return false; }
            value = r.value;
            open_bus = next;
        }
        for (lane = 0u; lane < 4u; ++lane) {
            (void)gbl_bus_project_write_lane(
                machine, destination + lane,
                (uint8_t)((value >> (lane * 8u)) & UINT32_C(0xFF)), 4u);
        }
    }
    machine->open_bus = open_bus;
    return true;
}
```

### Test selector registration
```c
/* tests/cpu_test.c, near the other groups */
static const cpu_test_function hle_cpufastset_functions[] = {
    /* copy rounding, fill rounding, overshoot, guard start, guard wrapped end,
       count zero, bit-26 ignored, r0/r1 advance, r2 preserved, r3 unchanged,
       mask-zero control, CpuSet unchanged */
};
CPU_TEST_GROUP("hle.cpufastset", N, hle_cpufastset_functions)
```
```cmake
# tests/core.cmake selector foreach
foreach(selector IN ITEMS ... hle hle.cpufastset hle.irq hle.wait boot_state)
```
```cmake
# tests/core.cmake, next to hle.runner.cpuset
gbl_add_test(
  NAME hle.runner.cpufastset
  LABELS gate hle integration runner
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -P "${CMAKE_SOURCE_DIR}/tests/gates/hle_runner_cpufastset.cmake")
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Hardcoded CpuSet planner for every registered service | Per-service planner tag dispatch (`gbl_cpu_hle_service_planner`) | Phase 52 | Add a new tag + switch case; never mis-execute as CpuSet. |
| `cpufastset` registered with planner `none` | `cpufastset` planner tag | Phase 53 (this phase) | The service becomes implemented; the not-implemented stop no longer applies. |
| Single `owned-hle-cpuset.gba` HLE ROM | Add `owned-hle-cpufastset.gba` | Phase 53 | The batch's evidence covers both memory services. |

**Deprecated/outdated:**
- `contracts/hle-services.json` cpufastset `return` text "registered in Phase 50 but
  not implemented" — replaced by implemented behavior.
- `docs/profile-agb-hle.md` "cpufastset is the remaining
  registered-but-unimplemented service" — replaced.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Count 0 is modeled as a named terminal guard stop (writes nothing), not a continuing no-op. | CpuFastSet decode contract | If the owner/planner prefers the CpuSet-style no-op, the stop reason, token, tests, and runner expectation differ. The requirement says "aborts"; the mechanism is a project choice. |
| A2 | The success path charges `4 + 2 * rounded` cycles. | CpuFastSet decode contract | A different cycle policy changes the `hle.cpufastset` cycle assertions; the policy is project-selected, not hardware. |
| A3 | Fill advances `r0` by 4 (single fixed word) and `r1` by `rounded*4`. | CpuFastSet decode contract | The secondary source says `r0`/`r1` "advance past their end addresses"; the fill `r0` step is not measured. |
| A4 | The guard sets `Z` (or not) is project-selected. | CpuFastSet decode contract | If the planner sets `Z`, the run-loop guard commit condition must include the new reason; tests must assert it. |
| A5 | The evidence manifest keeps its single `fixture` object; the new ROM is named by the gate, not the manifest artifact pin. | Evidence registration chain | If explicit per-ROM artifact coverage is required, the manifest schema and evidence gate must change. |
| A6 | The ROM uses a non-multiple-of-8 count (e.g., 1) to exercise rounding end-to-end. | Evidence registration chain | If the builder cannot fit eight data words + literals in `0x240` bytes, use count 8 and rely on unit tests for rounding. |

## Open Questions (RESOLVED)

All four questions were resolved before planning; the answers below match
53-CONTEXT.md and the Phase 53 plans.

1. **Count-0 mechanism (terminal stop vs continuing no-op). — RESOLVED: named terminal guard stop.**
   - What we know: the BIOS Reference says count 0 is "aborted by the guard, nothing
     written"; CpuSet's project model uses a continuing no-op for count 0.
   - Resolution: use a named terminal guard stop (`GBL_CPU_STOP_HLE_CPUFASTSET_GUARD`,
     runner token `hle-cpufastset-guard`) that sets `Z` and writes nothing, matching
     CONTEXT.md "Abort on count 0" and the established "named terminal stops; the guard
     writes nothing on refusal" pattern. Plans 01-03 implement, test, and evidence it.

2. **Guard `Z` flag. — RESOLVED: set `Z`.**
   - What we know: CpuSet's guard sets `Z`.
   - Resolution: CpuFastSet's guard also sets `Z` for consistency. Plan 01 asserts it and
     extends the run-loop guard-commit condition to include the new reason.

3. **`r3` on success. — RESOLVED: unspecified; not pinned.**
   - What we know: the hardware audit observed garbage (`0x0F080000`), and the context
     says "unspecified (do not pin)".
   - Resolution: emit no `r3` effect; the contract documents "unspecified; not pinned",
     and the tests assert `r3` is unchanged from its seeded value.

4. **Manifest artifact coverage. — RESOLVED: check ids only; no schema change.**
   - What we know: the manifest pins one `fixture.artifact` and the evidence gate requires
     exactly that key set.
   - Resolution: add the `cpu.hle.cpufastset` and `hle.runner.cpufastset` check ids only,
     keeping the single fixture object and pinned profiles; no manifest schema or gate change.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| C17 compiler | Core/runner/tests | ✓ | host toolchain | Docker/pinned lane if missing |
| CMake | Build/tests | ✓ | `3.25+` (preset requires) | — |
| Ninja | Build | ✓ | host | Makefiles |
| Python 3 | Hermetic gates | ✓ | `3.8+` | — |
| `gamebloke-run-control` | Runner/relocation gates | build target | — | — |
| `gbl_instruction_image` | Fixture generation | build target | — | — |

**Missing dependencies with no fallback:** none identified.
**Missing dependencies with fallback:** none identified.

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | CTest + in-repo TAP `cpu_test` selectors; Python `unittest` gates |
| Config file | `tests/core.cmake`, `tests/ci_gates.cmake`, `tests/inventory/ci.txt`, `CMakePresets.json` |
| Quick run command | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.cpufastset` |
| Full suite command | `cmake --workflow --preset ci` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| HLE-21 | 32-bit copy with count rounding and overshoot | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 |
| HLE-21 | Fill rounding and overshoot | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 |
| HLE-21 | Guard on start and rounded wrapped end | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 |
| HLE-21 | Count 0 abort writes nothing | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 |
| HLE-21 | Bit 26 ignored (always 32-bit) | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 |
| HLE-21 | `r0`/`r1` advance, `r2` preserved, `r3` unspecified | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 |
| HLE-21 | Mask-0 control keeps the no-BIOS SWI path | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 |
| HLE-21 | CpuSet planner/executor byte-identical | unit | `build/ci/cpu_test hle; build/ci/cpu_test hle.determinism` | ✅ existing |
| HLE-22 | Owned ROM runs under `agb-hle` and reports PASS/claim | integration | `ctest --test-dir build/ci -R "hle\.runner\.cpufastset"` | ❌ Wave 0 |
| HLE-22 | Mask-0 control on the same ROM | integration | same gate | ❌ Wave 0 |
| HLE-22 | Claim survives install/relocation | integration | `ctest --test-dir build/ci -R "runner\.relocation"` | ✅ existing (extend) |
| HLE-22 | Manifest/inventory reconcile | gate | `ctest --test-dir build/ci -R "gates\.hle\.evidence\.unit"` | ✅ existing (extend) |
| HLE-22 | Registry/planner parity | gate | `ctest --test-dir build/ci -R "gates\.hle\.parity\.unit"` | ✅ existing (extend) |

### Sampling Rate

- **Per task commit:** `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.cpufastset` (plus `hle`/`hle.irq`/`hle.determinism` for the dispatch refactor).
- **Per wave merge:** `cmake --workflow --preset ci`.
- **Phase gate:** Full suite green before `/gsd-verify-work`.

### Wave 0 Gaps

- [ ] `tests/cpu_test.c` — `hle_cpufastset_functions[]`, `CPU_TEST_GROUP("hle.cpufastset", N, ...)`, replace `test_hle_cpufastset_named_stop`, update the `hle` group count.
- [ ] `tests/fixtures/instruction_image.c` — `make_hle_cpufastset_image()` + emit `owned-hle-cpufastset.gba`.
- [ ] `CMakeLists.txt` — `GBL_OWNED_FIXTURE_NAMES` + `GBL_FIXTURE_INDEX_COMMAND` entry.
- [ ] `cmake/GenerateFixtureIndex.cmake` — detect/append/branch/check `synthetic-control-hle-cpufastset`.
- [ ] `tests/gates/hle_runner_cpufastset.cmake` — PASS + mask-0 (+ optional guard) controls.
- [ ] `tests/core.cmake` — `hle.cpufastset` selector + `hle.runner.cpufastset` gate.
- [ ] `tests/inventory/ci.txt` — two sorted rows.
- [ ] `contracts/hle-evidence.json` — two check ids.
- [ ] `tests/gates/test_hle_parity.py` — `PLANNERS` entry + updated wrong-tag control.
- [ ] `tests/runner_test.c` — update the `EF0C0000` stop expectation and add the guard token.
- [ ] `contracts/hle-services.json` — cpufastset implemented return/parameters/guard.
- [ ] `docs/profile-agb-hle.md`, `docs/evidence-contract.md` — implemented narrative, keep non-claims.

## Security Domain

`security_enforcement` is enabled in `.planning/config.json` (`"security_enforcement":
true`, ASVS level 1).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | — |
| V3 Session Management | no | — |
| V4 Access Control | no | — |
| V5 Input Validation | yes | Guest `r0/r1/r2` are untrusted: mask the count to 21 bits, round before the guard, evaluate the 32-bit-wrapped rounded span, refuse before any read/write. |
| V6 Cryptography | no | — |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Out-of-bounds source read into BIOS/unused space | Information disclosure / Tampering | Guard the rounded, 32-bit-wrapped source span below `0x02000000`; stop before any read. |
| Unbounded loop / DoS from a large count | Denial of service | 21-bit count mask bounds the loop; the runner cycle budget bounds the run; charge cycles once. |
| Destination overshoot into I/O/unmapped/BIOS space | Tampering | Document the overshoot; the existing bus projector no-ops non-memory destinations; do not add a new write path. |
| Integer overflow in `rounded * 4` | Tampering | `rounded` max `0x200000`, span max `0x800000`; use uint32 arithmetic and the wrapped-end guard. |
| BIOS/private content in CI | Information disclosure / rights | Owned synthetic generator only; no BIOS bytes, saves, or game dumps. |
| `r3` garbage leaking as a contract | Repudiation / correctness | Document `r3` as unspecified; do not pin a value. |

## Sources

### Primary (HIGH confidence)
- Repository, read directly this session: `src/cpu.c` (planner enum `146-160`, plan
  struct `165-179`, constants `35-51`, CpuSet plan `2595-2676`, dispatch `3075-3155`,
  CpuSet executor `5529-5610`, executor dispatcher `5655-5675`, guard commit
  `6080-6085`), `src/hle_services.h:18-24`,
  `include/gamebloke/gamebloke.h:616-626, 628-642`, `runner/run.c:1984-1989`,
  `contracts/hle-services.json`, `contracts/hle-evidence.json`,
  `tests/core.cmake:110-115, 434-441`, `tests/ci_gates.cmake:83-94`,
  `tests/inventory/ci.txt:126-129, 1012, 1285-1287`,
  `tests/gates/hle_runner.cmake`, `tests/gates/runner_relocation.cmake:443-481`,
  `tests/gates/test_hle_parity.py:70-89, 516-521`,
  `tests/gates/test_hle_evidence.py`, `tests/fixtures/instruction_image.c:603-674,
  752-757`, `cmake/GenerateFixtureIndex.cmake:67-73, 216-218, 302-305, 484-487`,
  `cmake/CheckHleServices.cmake:49-57`, `cmake/InventoryCompare.cmake:5-30`,
  `docs/profile-agb-hle.md:45-56, 92`, `docs/evidence-contract.md:474-490`,
  `.planning/config.json`.

### Secondary (MEDIUM confidence)
- GBA BIOS Reference, SWI 0x0C CpuFastSet:
  <https://retrointernals.github.io/gba-bios-reference/swi_0C_CpuFastSet/>
  (hardware-verified page; count rounding, overshoot, guard, register audit).
- GBATEK, BIOS Memory Copy:
  <https://problemkaputt.de/gbatek-bios-memory-copy.htm> (word count, bit 24, GBA
  round-up, BIOS-area rejection).
- Project research: `.planning/research/v15.0-first-visible-session/FEATURES.md:278-333`
  and `SUMMARY.md` (CpuFastSet decode, anti-feature of reusing CpuSet).

### Tertiary (LOW confidence — comparison only, never implementation source)
- mGBA / VBA-M / emibios HLE implementations (not read or copied; comparison only).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependency; existing targets read directly.
- Architecture: HIGH — the dispatch/executor/evidence seams were read directly.
- CpuFastSet semantics: MEDIUM — two secondary sources agree; identity is
  `secondary-source-qualified`.
- Pitfalls: HIGH — grounded in the read CpuSet paths and the documented differences.

**Research date:** 2026-12-10
**Valid until:** ~2027-01-09 (30 days for a stable, in-repo core change).
