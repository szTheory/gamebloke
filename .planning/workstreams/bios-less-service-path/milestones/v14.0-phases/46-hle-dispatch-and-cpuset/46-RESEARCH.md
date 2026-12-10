# Phase 46: HLE Dispatch and CpuSet - Research

**Researched:** 2026-12-09
**Domain:** ARM7TDMI SWI dispatch, GBA `CpuSet` HLE semantics, deterministic core/runner seams
**Confidence:** HIGH for integration points (read this session); MEDIUM for the specification-based `CpuSet` semantics (secondary-source-qualified); LOW for the register effects the hardware audit did not measure.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- Core seam: `gbl_machine_set_hle_services(machine, uint32_t mask)`; runner maps profile → mask; core stays profile-agnostic; unknown mask bits refused; clearing restores the no-BIOS path.
- Two new stops: `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` and `GBL_CPU_STOP_HLE_CPUSET_GUARD`; no-BIOS keeps `GBL_CPU_STOP_SWI_NO_BIOS` at the same PC/cycle.
- CpuSet effects: r3 = 0x170, r2/flags preserved, r0/r1 advanced on 32-bit copy and unchanged on 16-bit; labelled secondary-source-qualified.
- Control word: bits 0–20 count, bit 24 fill, bit 26 32-bit; count 0 no-op; odd counts legal; ignored bits ignored; guard checks source start and end < 0x02000000 and writes nothing.
- HLE: no BIOS vector fetch, no SVC mode/SPSR/bank change; documented project-selected cycle policy.
- Registry: hand-maintained C table + CMake parity gate against `contracts/hle-services.json`.

### Claude's Discretion
- Exact cycle constants within the documented project-selected policy, the internal handler signature, and the C table's layout, provided the semantics, stop names, and determinism above hold.

### Deferred Ideas (OUT OF SCOPE)
- Other BIOS services (`CpuFastSet`, LZ77, `VBlankIntrWait`/`IntrWait`, Halt, Div/Sqrt, affine, IRQ vector) — v2 requirements.
- Runner/owned-ROM integration and installed-consumer gate — Phase 47.
- Golden Sun replay — Phase 48.
- BIOS file execution, save access, real-time, presentation, license/release — out of scope owner gates.
</user_constraints>

## Project Constraints (from CLAUDE.md)

The project guide is `.claude/CLAUDE.md`, which points at the root `AGENTS.md`. Actionable directives for this phase:

- **Rights:** no Nintendo BIOS bytes, no BIOS file, no save data, no credentials, no unlicensed content in source control or public CI. Author original, specification-based code; do not copy HLE from mGBA (MPL-2.0), VBA-M (GPL-2.0), emibios (LGPL-3.0), or retail-BIOS disassembly. Do not use the owner BIOS as a source of disassembly or bytes.
- **One canonical machine, small adapters:** the core stays profile-agnostic; the runner adapts the profile. No compile-time profile fork.
- **Determinism:** keep machine behavior separate from host clocks, files, controller discovery, windowing, audio/video presentation, persistent writes, and multiplayer transport. Use deterministic, timed input and fresh state.
- **Evidence labels:** describe accuracy/compatibility by exact machine, BIOS mode, cartridge/save device, peripheral, and evidence. A boot, title, test score, matching hash, or agreement with another emulator alone does not establish compatibility or hardware accuracy. Keep accepted decisions, observations, measurements, inferences, recommendations, and unknowns distinct.
- **Verification:** target zero owner UAT for objectively machine-checkable behavior. Automate useful verification early; give important gates a meaningful negative control; missing and skipped checks must be visible. Run the canonical local workflow before long hosted CI.
- **Dependencies:** prefer a small, flat dependency tree; add a dependency only when its concrete value outweighs lifetime, platform, license, and supply-chain cost.
- **Claims:** no BIOS equivalence, compatibility, accuracy, playability, real-time, or presentation claim from this phase.

## Summary

Phase 46 turns the validated `hle:cpuset` profile into an executable core capability without changing the default `agb` path. The decisive integration point is **decode**, not exception entry: when the HLE mask is non-zero and the SWI service is registered, the core must schedule an ordinary sequential unit (next-instruction fetch, no `GBL_EXCEPTION_SWI`, no SVC entry, no vector 8) that performs the `CpuSet` memory effects and commits the documented register effects. When HLE is on but the service is not registered, or the `CpuSet` source guard trips, the core stops terminally with one of the two new named reasons. When the mask is zero, the existing `GBL_EXCEPTION_SWI` path must remain byte-identical, including the `GBL_CPU_STOP_SWI_NO_BIOS` stop at vector 8 and its cycle.

The `CpuSet` semantics are secondary-source-qualified. The GBA BIOS Reference hardware audit confirms: r0 = source, r1 = destination, r2 = control; bits 0–20 count, bit 24 fixed-source fill, bit 26 32-bit (0 = 16-bit); bits 21–23, 25, 27–31 ignored; the count is in units, so odd counts are legal; count 0 aborts the transfer (Z set, nothing transferred); the guard aborts when source start or source end is below `0x02000000` and sets Z; r3 is left at `0x170`; r2 and CPSR are preserved on the tested transfer paths; 16-bit copy leaves r0/r1 unchanged; 32-bit fill advances r0 by 4 and r1 past the written region. The page explicitly does **not** measure 16-bit fill or 32-bit copy register effects and lists overlap and the exact guard intent as open questions. Those gaps must be documented as project-selected, not hardware-qualified. The project treats count 0 as a continuing no-op (not a terminal stop) and the guard as the terminal stop; see the Assumptions Log and Open Questions.

The main planning risks are: extracting the ARM service number from bits 23:16 rather than the low byte; double-charging cycles because the existing exception entry charges an internal cycle inside `gbl_cpu_enter_exception`; using `gbl_bus_read`/`gbl_bus_write` for a large `CpuSet` (adds bus cycles and cannot fit the 16-slot/20-operation unit model); performing partial writes before the cycle/trace preflight; and forgetting the two exhaustive stop-reason switches or the pinned ARM-coverage stop set. The phase should add a closed C service table with a parity gate, a table-driven `cpu_test` matrix, runner classification/mapping controls, and a fresh-process determinism gate.

**Primary recommendation:** Intercept SWI in `gbl_cpu_decode`/`gbl_cpu_decode_thumb` behind `machine->hle_service_mask`; schedule a normal sequential unit for a registered service, a terminal decode stop for an unregistered service or tripped guard; perform `CpuSet` with region-mapped direct/projected memory access and one fixed project-selected internal cycle charge; leave the mask-0 path untouched.

### Verbatim in-repo values (read this session)

These are the exact values the implementation must match; do not paraphrase them in code or gates.

```json
/* contracts/hle-services.json:5-11 */
"name": "cpuset",
"swi": 11,
"encodings": {
  "thumb": "DF0B",
  "arm": "EF0B0000"
},
"identity_basis": "secondary-source-qualified",
```

```json
/* contracts/hle-services.json:16-22 */
"parameters": {
  "r0": "source address; fill value when bit 24 is set",
  "r1": "destination address",
  "r2": "control: bits 0-20 unit count; bit 24 fixed-source fill; bit 26 32-bit units; bits 21-23,25,27-31 ignored"
},
"guard": "source start and source end must not lie in 0x00000000-0x01FFFFFF; aborted transfer sets Z",
"return": "no defined return value",
```

```json
/* profiles/agb-hle.json:8-11 */
"bios_provider": "hle:cpuset",
"hle": {
  "services": ["cpuset"]
},
```

```c
/* include/gamebloke/gamebloke.h:614-615 (existing tail; append new values after 16) */
GBL_CPU_STOP_STOP_REQUESTED = 15,
GBL_CPU_STOP_HALT_DEADLOCK = 16
```

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-04 | ARM and Thumb SWI dispatch by service number with correct return PC/ISA; condition-false SWI no-op; unsupported service named terminal stop. | Decode anchors at `src/cpu.c:2500-2502` (Thumb `DF00`) and `src/cpu.c:3196-3206` (ARM `0F`); condition-false annul at `src/cpu.c:3154-3162`; sequential fetch/return at `src/cpu.c:892-906` and `src/cpu.c:5393-5425`; ARM service number is bits 23:16 (`src/cpu.c:3196`, `45-SWI-0B-IDENTITY.md:15-19`). |
| HLE-05 | `hle:cpuset` copies/fills 16/32-bit units with count/width/fill control bits; BIOS/unused guard; documented register/mode effects. | Contract at `contracts/hle-services.json:5-24`; control/guard semantics from the GBA BIOS Reference (secondary-source-qualified); register/flag commit pattern at `src/cpu.c:1048-1073`; direct/projected memory helpers at `src/bus.c:758-808`, `src/bus.c:811-893`. |
| HLE-06 | No BIOS vector fetch, no SVC mode/SPSR/bank change, documented cycle policy; no-BIOS control unchanged. | Exception entry is the only vector/SVC path (`src/cpu.c:599-607`, `src/cpu.c:714-779`); the HLE unit must take the normal fetch/commit path (`src/cpu.c:5393-5425`); cycle charge via `gbl_bus_internal` (`src/bus.c:1194-1217`); no-BIOS tests at `tests/cpu_test.c:823-892`, `tests/cpu_test.c:12680-12701`. |
| HLE-07 | CpuSet matrix (copy/fill, 16/32-bit, count 0, guard, unaligned, ignored bits, overlap) and negative controls; two fresh processes identical trace/cycles/mailbox. | Existing test harness and groups at `tests/cpu_test.c:18180-18238`, `tests/core.cmake:404-434`; runner stop matrix at `tests/runner_test.c:145-251`; determinism pattern at `tests/gates/determinism_case.cmake:300-361`; parity-gate pattern at `tests/gates.cmake:241-265` and `cmake/CheckHleServices.cmake:130-230`. |

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| SWI decode and service-number extraction | CPU/core (`src/cpu.c`) | — | The interpreter owns the opcode, CPSR/ISA state, and the pipeline; no runner knowledge is needed. |
| HLE activation mask and service registry | Core machine (`src/machine.c`, `src/cpu.c`) | Public header seam | The core stays profile-agnostic; the runner supplies a mask through a setter. |
| `CpuSet` memory effects | CPU/core HLE handler | Bus memory projection | The handler owns the control word/guard/register plan; bus helpers own region semantics. |
| Cycle policy | CPU/core (`gbl_bus_internal` + unit preflight) | — | All time must flow through the canonical time authority, not direct `master_cycles` writes. |
| Profile → mask mapping | Runner (`runner/run.c`) | Public header mask macro | The runner reads `bios_provider` and maps only registered names; the core does not parse profiles. |
| Stop classification/result strings | Runner (`runner/run.c`) | Public stop enum | The core names the stop; the runner maps it to the stable result token. |
| C-table/contract parity | Build/CI (CMake + Python gate) | Contract authority | The contract remains the authority; the gate prevents drift. |
| Fresh-process determinism | Test/CI | Core state helpers | Two OS processes exercise the same production code and compare digests. |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| C17 compiler (Apple clang / GCC) | host toolchain; `Apple clang 21.0.0` observed | Compile the core, runner, and tests | Existing project language; no new runtime dependency. |
| CMake / CTest | 4.4.3 observed; project floor 3.25 | Build, test registration, gate orchestration | Existing canonical workflow (`cmake --workflow --preset ci`). |
| Python 3 | 3.15.2 observed; project uses `Python3_EXECUTABLE` | Static parity/determinism gates | Existing gate pattern (`tests/gates/test_phase45_records.py`, `tests/ci_gates.cmake:37-45`). |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `gbl_bus_project_read` | existing core API (`include/gamebloke/gamebloke.h:928-933`) | Non-mutating region-accurate reads for `CpuSet` sources | Read source units without advancing time or committing a bus transaction. |
| `gbl_bus_project_vram_lane` | existing core API (`include/gamebloke/gamebloke.h:937-940`) | Mode-aware VRAM/PRAM/OAM byte writes | If the planner supports video-memory destinations. |
| `gbl_bus_internal` | existing core API (`src/bus.c:1194-1217`) | Charge the fixed HLE cycle policy through the time authority | Charge `dispatch + per-unit` before the next fetch. |
| `gbl_cpu_commit_effects` | existing core helper (`src/cpu.c:1048-1073`) | Commit r0/r1/r3 and Z effects | Reuse the unit register/status effect model instead of writing CPSR/registers directly. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Decode-time dispatch | Intercept inside the exception unit execution block (`src/cpu.c:5204`) | Intercepting after `GBL_EXCEPTION_SWI` is scheduled means the unit already carries exception semantics and the no-BIOS control becomes harder to keep byte-identical; decode is cleaner. |
| Sequential-unit HLE success | Call `gbl_cpu_enter_exception` then rewrite SVC/vector | Enters SVC, writes LR/SPSR, and fetches/points at vector 8; violates HLE-06. |
| Fixed internal cycle charge | Bus-quoted reads/writes per unit | Adds unbounded bus cycles, conflicts with the locked "fixed overhead + per-unit" policy, and cannot fit the 16-slot/20-operation unit model for large counts. |
| Hand-maintained C table + parity gate | Generate the table from JSON at build time | The locked decision is a hand-maintained C table with a parity gate; generation would change the authority/review model. |

**Installation:**

```bash
# No new packages. The phase uses the existing CMake/CTest/C toolchain.
cmake --workflow --preset ci
```

**Version verification:** No package versions are introduced by this phase. The toolchain versions above were observed this session (`cmake --version`, `cc --version`, `python3 --version`, `ctest --version`); the build tree `build/ci` is configured with `GBL_LANE=ci`.

## Package Legitimacy Audit

No external packages are installed by this phase. The implementation is C in the existing `gamebloke_core` target plus CMake/CTest/Python gates already in the repository. No registry legitimacy check or postinstall inspection is required.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```text
Guest instruction stream
        |
        v
+-----------------------------+
| gbl_cpu_decode              |
|  pipeline[0].opcode         |
|  condition check (ARM)      |
+-----------------------------+
        |
        | SWI opcode (Thumb DFxx / ARM 0Fxxxxxx)
        v
+-----------------------------+       mask == 0
| gbl_cpu_dispatch_swi        |-------------------------------> GBL_EXCEPTION_SWI
|  service = imm8 / bits23:16 |                                 (SVC, vector 8,
+-----------------------------+                                  SWI_NO_BIOS stop)
        |
        | mask has service bit            | mask on, service not registered
        v                                 v
+-----------------------------+   +-----------------------------+
| GBL_CPU_UNIT_HLE_SWI        |   | GBL_CPU_UNIT_HLE_STOP       |
|  plan: guard/count/width    |   |  UNSUPPORTED_HLE_SWI        |
|  fetch next instruction     |   +-----------------------------+
|  fixed internal cycles      |                 |
+-----------------------------+                 v
        |                             terminal stop, 0 cycles
        | guard tripped               0 instructions, PC unchanged
        v
+-----------------------------+
| GBL_CPU_UNIT_HLE_STOP       |
|  HLE_CPUSET_GUARD           |
+-----------------------------+

GBL_CPU_UNIT_HLE_SWI execution:
  charge fixed internal cycles (gbl_bus_internal)
  perform CpuSet units (projected reads + region writes)
  commit r0/r1/r3 and Z effects (gbl_cpu_commit_effects)
  fetch next instruction (existing gbl_cpu_fetch_unit)
  advance pipeline/execution_address (existing generic path)
```

### Recommended Project Structure

```text
src/
├── cpu.c                 # decode dispatch, HLE unit execution, stop mapping
├── machine.c             # setter seam, mask storage/reset
├── hle_services.h        # closed hand-maintained service table (name, SWI, mask)
└── bus.c                 # existing project_read/project_vram_lane/internal helpers
include/gamebloke/
└── gamebloke.h           # mask macro, setter declaration, two stop enum values
runner/
└── run.c                 # profile → mask mapping, stop classification
tests/
├── cpu_test.c            # hle matrix, no-BIOS control, determinism digest
├── runner_test.c         # stop JSON matrix, in-process mapping/classification
├── core.cmake            # register cpu.hle selector
├── gates.cmake           # hle.parity and hle.determinism registration
├── gates/
│   ├── test_hle_parity.py       # C table ↔ contracts/hle-services.json
│   └── hle_determinism.cmake    # two fresh processes compare digests
└── inventory/            # ci.txt, asan.txt, hygiene.txt lane snapshots
```

### Pattern 1: Setter seam mirroring `gbl_machine_set_power_state`

**What:** Add `gbl_time_status gbl_machine_set_hle_services(gbl_machine *, uint32_t)` next to the existing power-state seam. Validate the machine and mask, refuse unknown bits without mutation, store the mask, and let mask 0 restore the exact no-BIOS path.

**When to use:** Every HLE activation, including the runner's profile mapping and core tests.

**Existing pattern to mirror:**

```c
/* Source: src/machine.c:5943-5954 (existing) */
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

The mask needs storage in `gbl_machine` (near `power_state`); the public interface is the setter, not the field. `gbl_machine_clear_mutable_state` (`src/machine.c:5772-5863`) is the reset point.

### Pattern 2: Decode-time service dispatch before exception scheduling

**What:** Replace the two direct `gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI)` calls with a dispatch helper that reads the mask and service number. Mask 0 calls the existing exception scheduler; a registered service schedules the HLE unit; anything else schedules the terminal HLE stop.

**When to use:** Thumb `DF00` (`src/cpu.c:2500-2502`) and ARM `0F000000` (`src/cpu.c:3196-3206`) only. Do not route UND, coprocessor, IRQ, or FIQ through it.

**Existing pattern to mirror:**

```c
/* Source: src/cpu.c:1707-1714 (existing) */
static bool gbl_cpu_schedule_exception(gbl_cpu_unit *unit,
                                      gbl_exception_kind kind)
{
    unit->kind = GBL_CPU_UNIT_EXCEPTION;
    unit->exception_kind = kind;
    unit->internal_cycles = (uint8_t)1u;
    return gbl_cpu_refresh_cycle_cost(unit);
}

/* Source: src/cpu.c:892-906 (existing) */
static bool gbl_cpu_schedule_sequential_fetch(gbl_cpu_unit *unit,
                                              uint32_t address, bool thumb)
{
    const uint8_t width = thumb ? (uint8_t)GBL_CPU_HALF_WIDTH
                                : (uint8_t)GBL_CPU_WORD_WIDTH;
    ...
    unit->fetch_count = (uint8_t)1u;
    unit->fetch_width = width;
    unit->fetch_address[0] = address;
    unit->fetch_class[0] = GBL_BUS_CLASS_SEQUENTIAL;
    return gbl_cpu_refresh_cycle_cost(unit);
}
```

### Pattern 3: Normal sequential unit for the HLE success

**What:** The HLE success unit is a non-exception unit with one sequential fetch, a fixed `uint64_t` internal cycle charge, no data slots, and up to three register effects plus one status effect. It flows through the existing preflight, trace staging, fetch, commit, and pipeline-advance path.

**When to use:** Registered service dispatch only.

**Existing path to reuse:**

```c
/* Source: src/cpu.c:5393-5425 (existing) */
if (unit.kind != GBL_CPU_UNIT_REFILL &&
    !gbl_cpu_fetch_unit(machine, &unit, fetched, &run_options,
                        trace_records, &trace_record_count)) { ... }
...
} else {
    gbl_cpu_commit_effects(&machine->cpu, &unit);
    machine->cpu.execution_address = machine->cpu.pipeline[1].address;
    machine->cpu.pipeline[0] = machine->cpu.pipeline[1];
    machine->cpu.pipeline[1] = fetched[0];
    machine->cpu.retired_instructions++;
    run_result.instructions++;
}
```

### Pattern 4: Preflight-before-effects atomicity

**What:** The fixed HLE cycle cost must be part of `unit.cycle_cost` before any memory write. The existing run loop builds time operations, preflights the cycle budget and trace capacity, and only then executes. A count that exceeds the remaining budget must return `GBL_RUN_TIMEOUT` with no partial writes.

**When to use:** Every HLE unit, especially large counts and the guard negative control.

**Existing anchors:** `gbl_cpu_preflight` (`src/cpu.c:3306-3475`), `gbl_cpu_build_time_operations` (`src/cpu.c:4137-4294`), and the run-loop order (`src/cpu.c:5136-5182`).

### Pattern 5: Closed C table + parity gate

**What:** Keep a hand-maintained service list with `(name, swi, mask)` entries in `src/hle_services.h` (macro list) or a small static array in `src/cpu.c`. A Python unittest reads the list and `contracts/hle-services.json`, compares the name/SWI sets exactly, and reports a stable finding. The contract remains the authority.

**When to use:** Any service added or renamed; the gate runs in the ci and hygiene lanes.

**Existing pattern:** `cmake/CheckHleServices.cmake:44-49` pins `cpuset` and SWI 11; `tests/gates/hle_case.cmake` mutates copies; `tests/ci_gates.cmake:37-45` registers a Python unittest for both lanes.

### Anti-Patterns to Avoid

- **Routing HLE through `gbl_cpu_enter_exception`:** it writes the SVC bank, SPSR, LR, and vector PC; HLE-06 forbids all of that.
- **Using `gbl_bus_read`/`gbl_bus_write` for every CpuSet unit:** each call commits its own time quote; a 21-bit count cannot fit the 16 data-slot/20 time-operation unit model and would violate the fixed cycle policy.
- **Extracting the ARM service from `opcode & 0xFF`:** `EF00000B` is `SWI #0x0B`, not `CpuSet`; the service is bits 23:16 (`EF0B0000`).
- **Evaluating the guard after writes:** the guard must be planned before any memory effect; "writes nothing" is a tested postcondition.
- **Adding a global/static HLE mask:** breaks per-instance determinism and the "one binary runs both profiles" requirement.
- **Adding HLE stop rows to `diagnostics/armv4t/cases.json`:** `cmake/CheckArmCoverage.cmake:1123-1138` pins exactly four guest-stop reasons; update that validator or keep HLE stops out of the ARM matrix.
- **Tracing internal CpuSet memory effects:** `GBL_CPU_TRACE_UNIT_RECORD_MAX` is 19 (`src/cpu.c:155-156`); large counts cannot be traced as bus records. Trace the SWI instruction and the next fetch only.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Region-accurate reads without time advance | A new address decoder/read switch in `cpu.c` | `gbl_bus_project_read` (`include/gamebloke/gamebloke.h:928-933`, `src/bus.c:758-808`) | It already handles EWRAM/IWRAM/PRAM/VRAM/OAM/ROM/IO/unmapped, ROM tail, and open-bus latching without mutating the machine. |
| Mode-aware video-memory writes | A new VRAM/PRAM/OAM byte writer | `gbl_bus_project_vram_lane` (`include/gamebloke/gamebloke.h:937-940`) | It applies the DISPCNT mode-dependent lane transform consistently with canonical bus writes. |
| Register/flag commit | Direct `cpu->r0_7[...] = ...` or CPSR bit pokes in the HLE handler | `gbl_cpu_commit_effects` + `gbl_cpu_register_effect`/`gbl_cpu_status_effect` (`src/cpu.c:94-106`, `src/cpu.c:1048-1073`) | Keeps bank/CPSR semantics and effect ordering consistent with every other instruction. |
| Cycle/time accounting | Direct `machine->master_cycles += ...` | `gbl_bus_internal` (`src/bus.c:1194-1217`) plus the existing preflight/preview | The time authority dispatches events, enforces overflow, and keeps `master_cycles` consistent with `run_result.cycles`. |
| Fetch cycle quotes | Hardcoded fetch cost | `gbl_bus_quote`/`gbl_bus_quote_waitcnt` via the unit time operations | WAITCNT and region costs stay authoritative. |
| Profile parsing | A general JSON parser or a new library in the runner | The existing bounded `gbl_runner_read_profile` scanner (`runner/run.c:997-1060`) | The runner stays dependency-free and treats the profile as hostile input. |
| Contract validation | A second JSON schema validator | `cmake/CheckHleServices.cmake` and `cmake/GblJson.cmake` | The closed registry validator already pins schema, service, SWI, encodings, identity, and ceiling. |
| Determinism comparison | Ad-hoc `memcmp` of whole machines across independent instances | `tests/state_check.h` canonical comparison + the existing fresh-process gate pattern | Pointer/allocator fields make whole-struct comparison unsafe across independent instances. |
| ARM service-number decoding | A new SWI table keyed by the low byte | Bits 23:16 of the ARM comment (`(opcode >> 16) & 0xFF`) and the Thumb imm8 (`opcode & 0xFF`) | The GBA BIOS interprets only the upper 8 bits of the 24-bit ARM comment; the contract pins `EF0B0000`. |

**Key insight:** The core already has the exact primitives needed for a bounded HLE service: a sequential-unit pipeline, a register/status effect committer, a non-mutating region read projector, and a time authority. The phase's value is in wiring them in the right order and leaving the no-BIOS path untouched, not in inventing new infrastructure.

## Common Pitfalls

### Pitfall 1: Wrong ARM service-number extraction

**What goes wrong:** The HLE dispatch treats `EF00000B` (`SWI #0x0B`) as `CpuSet`. The guest executes the wrong service or continues when it should stop.
**Why it happens:** The Thumb encoding is `DF0B` and it is tempting to mask the low byte for both ISAs. The GBA BIOS uses the upper 8 bits of the 24-bit ARM comment.
**How to avoid:** For ARM, compute `service = (opcode >> 16) & 0xFF`; for Thumb, `service = opcode & 0xFF`. Test `EF0B0000` (dispatch), `EF00000B` (unsupported), and `EF0B0000` with a non-AL condition that passes.
**Warning signs:** `EF00000B` dispatches to `CpuSet`; the ARM `SWI #0x0B` test does not produce `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI`.
**Citation:** `45-SWI-0B-IDENTITY.md:15-19`; `contracts/hle-services.json:7-10`; `src/cpu.c:3196-3206`.

### Pitfall 2: Accidentally entering SVC / fetching vector 8

**What goes wrong:** The HLE path calls `gbl_cpu_enter_exception` or schedules `GBL_EXCEPTION_SWI`, so the guest enters SVC, writes LR/SPSR, sets PC to 8, and stops `SWI_NO_BIOS`.
**Why it happens:** The existing decode calls `gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI)` at both SWI sites; the HLE branch must replace that call, not wrap it.
**How to avoid:** Dispatch at decode; for a registered service, schedule `GBL_CPU_UNIT_HLE_SWI` with a sequential fetch and no exception kind. Assert CPSR mode, SVC bank, SPSR, and trace have no exception record.
**Warning signs:** The HLE trace contains a `GBL_TRACE_EXCEPTION` record; `execution_address == 8`; `cpu.spsr[2]` changes.
**Citation:** `src/cpu.c:599-607`, `src/cpu.c:714-779`, `src/cpu.c:5204-5280`; no-BIOS assertions at `tests/cpu_test.c:866-890`, `tests/cpu_test.c:12680-12701`.

### Pitfall 3: Double-charging the exception/internal cycle

**What goes wrong:** The HLE unit charges the dispatch overhead and the generic path also charges something, so the total is off by one or more cycles.
**Why it happens:** The existing exception path's `gbl_cpu_enter_exception` calls `gbl_bus_internal(machine, 1)` (`src/cpu.c:746`), while the run loop also adds `unit.cycle_cost` (`src/cpu.c:5251`). The exception unit's `internal_cycles = 1` is a bookkeeping mirror, not a second charge. The HLE path must charge its own policy exactly once.
**How to avoid:** Use a dedicated `uint64_t` HLE internal-cycle field, include it in `gbl_cpu_unit_cost`, append one `GBL_TIME_OPERATION_INTERNAL`, and charge it once with `gbl_bus_internal` before the fetch. Assert `run_result.cycles == bus_cycles + internal_cycles == master_cycles delta`.
**Warning signs:** `run_result.cycles` disagrees with `machine->master_cycles - start_cycle`; the HLE cycle assertion is one higher than the policy.
**Citation:** `src/cpu.c:742-753`, `src/cpu.c:198-276`, `src/cpu.c:4137-4294`, `src/cpu.c:5282-5294`.

### Pitfall 4: Using the bus for the CpuSet loop

**What goes wrong:** A large `CpuSet` is implemented as `count` calls to `gbl_bus_read`/`gbl_bus_write`. Each call commits its own time quote, the cycle total becomes bus-dependent instead of the locked fixed policy, and the unit model's data-slot/time-operation bounds are exceeded.
**Why it happens:** The bus helpers are the obvious memory access path.
**How to avoid:** Use `gbl_bus_project_read` for source reads (no time advance) and direct/projected writes for the destination; charge only the fixed internal policy plus the next fetch. Document the supported destination regions.
**Warning signs:** The CpuSet cycle count varies with WAITCNT or region; the unit tries to build more than `GBL_TIME_OPERATION_MAX` operations.
**Citation:** `src/bus.c:758-808`, `src/bus.c:811-893`, `src/cpu.c:164-166` (`GBL_TIME_OPERATION_MAX`).

### Pitfall 5: Partial writes before preflight/guard

**What goes wrong:** The handler writes some units before discovering the guard violation or the cycle budget refusal; the machine is partially mutated on a terminal stop/timeout.
**Why it happens:** The guard and cycle cost are checked in the middle of the copy loop.
**How to avoid:** Plan the guard/count/width and total cycle cost at decode; preflight the budget and trace capacity before execution; perform all writes only after preflight passes. The guard abort path must write nothing.
**Warning signs:** A guard negative control changes destination bytes; a too-small budget leaves partial memory changes.
**Citation:** `src/cpu.c:5136-5182`; `contracts/hle-services.json:21`; the existing "leaves machine unchanged on refusal" pattern in `gbl_cpu_preflight`.

### Pitfall 6: Count 0 treated as a terminal stop or a write

**What goes wrong:** Count 0 stops the machine or writes one unit; the specification says it aborts with Z set and transfers nothing.
**Why it happens:** The guard/abort path and the transfer path are conflated.
**How to avoid:** Check count 0 first: no writes, no terminal stop, set Z, continue to the next instruction, charge the dispatch policy. The guard is a separate terminal stop.
**Warning signs:** Count 0 produces `HLE_CPUSET_GUARD` or a memory change; Z is not set.
**Citation:** GBA BIOS Reference (count zero returns with Z set); `contracts/hle-services.json:19-21`; CONTEXT "Count 0 is a no-op."

### Pitfall 7: Treating unmeasured register effects as hardware fact

**What goes wrong:** The implementation claims hardware-qualified r0/r1/r3 effects for 16-bit fill and 32-bit copy, which the audit did not measure.
**Why it happens:** The reference gives a clean table for 16-bit copy and 32-bit fill only.
**How to avoid:** Implement the measured paths exactly; for the unmeasured combinations, choose a documented addressing-mode rule (32-bit advances, 16-bit unchanged; 32-bit fill r0 += 4) and label it project-selected/secondary-source-qualified. Do not claim hardware qualification.
**Warning signs:** Docs/tests call the register effects "hardware-verified"; the 16-bit fill test asserts an unmeasured delta.
**Citation:** GBA BIOS Reference "Open questions"; `contracts/hle-services.json:11-23`; CONTEXT register-effects decision.

### Pitfall 8: Unaligned and overlap policies left undefined

**What goes wrong:** The CpuSet produces different bytes depending on whether the implementation aligns down or copies byte-wise, and overlap behavior is accidental.
**Why it happens:** The reference says the ARM7TDMI forces alignment but does not define HLE behavior; overlap is listed as an open question.
**How to avoid:** Choose one documented policy. Recommended: align each access down to the unit width (matching the CPU's ARM7 policy at `src/cpu.c:1168-1183`) and copy in ascending unit order (the project's defined overlap behavior). Pin both in the matrix.
**Warning signs:** The unaligned test depends on the host `memcpy`; the overlap test result is not stated in the plan.
**Citation:** GBA BIOS Reference "Alignment"/"Open questions"; CONTEXT "Overlap behavior follows sequential unit order."

### Pitfall 9: Missing exhaustive stop-reason switches

**What goes wrong:** Adding enum values leaves `gbl_cpu_stop_result` or `gbl_runner_classify_guest_stop` without cases; `-Wall`/`-Wswitch` or a wrong default maps the new stop to `BUS_ERROR`/`guest-stop`.
**Why it happens:** There are two exhaustive switches over `gbl_cpu_stop_reason`.
**How to avoid:** Add both new values to the `GBL_RUN_REASON_GUEST_STOP` group in `gbl_cpu_stop_result` and add both named cases in the runner classifier; extend `tests/runner_test.c:145-231`. The result validator's termination check accepts any named token (`^[a-z0-9]+(-[a-z0-9]+)*$`, `cmake/CheckResult.cmake:2598`), so no result-contract change is needed for `unsupported-hle-swi` / `hle-cpuset-guard`; the special `no-bios-*` matching rule does not apply to them.
**Warning signs:** `unsupported-hle-swi` is reported as `bus-error` or `guest-stop`; the compiler warns on the switch.
**Citation:** `src/cpu.c:4053-4082`; `runner/run.c:1842-1894`.

### Pitfall 10: Hidden pinned gates for guest-stop reasons

**What goes wrong:** Adding HLE stops to the ARM diagnostics matrix fails `cmake/CheckArmCoverage.cmake` and `cmake/BuildArmDiagnostics.cmake`, which pin exactly four guest-stop reasons.
**Why it happens:** The ARM matrix is a separate diagnostics authority with pinned counts.
**How to avoid:** Keep the HLE matrix in `tests/cpu_test.c`/`tests/runner_test.c`; if an ARM diagnostic row is required, update `expected_stop_reasons`, `guest_stop_count`, and the `BuildArmDiagnostics` regex together.
**Warning signs:** `coverage: source-boundary-counts` or `arm-diagnostics: guest-stop-source-invalid`.
**Citation:** `cmake/CheckArmCoverage.cmake:1123-1138`; `cmake/BuildArmDiagnostics.cmake:876-884`.

### Pitfall 11: Struct-size change and reset semantics

**What goes wrong:** Adding the mask field changes `sizeof(gbl_machine)`; a caller that allocates the struct by value without recompiling breaks. If reset clears the mask, a test that resets after setting HLE silently falls back to no-BIOS.
**Why it happens:** The setter needs storage; `gbl_machine_clear_mutable_state` is the reset path.
**How to avoid:** Treat the setter as the public interface; add the field near `power_state`; document the size change; clear the mask in `gbl_machine_clear_mutable_state` (consistent with the input timeline) and re-set it after any reset in tests. The v1 API allocates `sizeof(gbl_machine)` internally (`src/api_v1.c:363`).
**Warning signs:** A test expects HLE after `gbl_machine_reset` but gets `SWI_NO_BIOS`; an external consumer's struct size assertion fails.
**Citation:** `include/gamebloke/gamebloke.h:840-884`; `src/machine.c:5772-5863`; `src/api_v1.c:358-363`.

### Pitfall 12: Runner maps unknown `hle:` names to services

**What goes wrong:** A `--profile` file with `hle:foo` enables something or crashes; the runner reader is grammar-only and does not enforce registry closure.
**Why it happens:** Profile lint enforces closure, but the runner accepts any grammar-valid provider.
**How to avoid:** The runner mapping must enable only known names (`cpuset`); unknown names leave HLE off. The profile lint remains the refusal authority for real profiles. Add a runner test with `hle:unknown` and `owned-arm-swi.gba` expecting `no-bios-swi` (HLE off) or the documented safe behavior.
**Warning signs:** `hle:unknown` changes the stop from `no-bios-swi`; the mapping function uses a substring match instead of an exact name.
**Citation:** `runner/run.c:395-429` (grammar), `runner/run.c:997-1060` (reader), `cmake/CheckProfile.cmake` `bad-hle-service` closure.

### Pitfall 13: Stale documentation claims

**What goes wrong:** `docs/profile-agb-hle.md:44-47` says "HLE dispatch and `cpuset` execution are not implemented until Phase 46"; `docs/evidence-contract.md:484` says "There is no BIOS execution/HLE." After this phase both statements are false.
**Why it happens:** Phase 45 wrote the profile before the implementation existed.
**How to avoid:** Update the two statements in Phase 46 (small doc task) or explicitly defer them to Phase 49's evidence close-out. Do not let a checked-in doc contradict the shipped behavior.
**Warning signs:** A reviewer finds the stale sentence; the evidence contract's capability statement is false.
**Citation:** `docs/profile-agb-hle.md:44-47`; `docs/evidence-contract.md:474-489`.

### Pitfall 14: Determinism tests compare pointers or forget the mask

**What goes wrong:** Two fresh processes differ because the digest includes a pointer/allocator field, or one instance has the mask set and the other does not.
**Why it happens:** Whole-struct `memcmp` across independent instances is unsafe; the mask is host configuration.
**How to avoid:** Use `tests/state_check.h` canonical comparison or a field-bounded digest; set the same mask on both instances/processes; compare trace bytes, cycle components, and mailbox status/case_id separately.
**Warning signs:** The determinism gate fails only on an address field; one run reports `SWI_NO_BIOS` and the other HLE.
**Citation:** `tests/state_check.h:583-612`; `tests/determinism_test.c:609-653`; `tests/gates/determinism_case.cmake:300-361`.

## Code Examples

These are **existing** source patterns to mirror. The phase objective forbids proposing new implementation code; the planner should reuse these shapes rather than copy a new algorithm wholesale.

### Existing SWI exception entry (the path HLE must bypass)

```c
/* Source: src/cpu.c:599-607 */
case GBL_EXCEPTION_SWI:
    destination_mode = GBL_CPU_MODE_SVC;
    vector = 8u;
    stop_reason = GBL_CPU_STOP_SWI_NO_BIOS;
    if (!gbl_cpu_address_add(context->current_address, instruction_width,
                             &return_address)) {
        return false;
    }
    break;
```

The no-BIOS control relies on this exact plan. The HLE path must not call `gbl_cpu_enter_exception` (`src/cpu.c:714-779`), which writes `spsr[plan.spsr_index]`, `cpsr`, `lr`, `execution_address = plan.vector`, and `stop_reason = plan.stop_reason`.

### Existing sequential-unit commit (the HLE success path)

```c
/* Source: src/cpu.c:5418-5425 */
} else {
    gbl_cpu_commit_effects(&machine->cpu, &unit);
    machine->cpu.execution_address = machine->cpu.pipeline[1].address;
    machine->cpu.pipeline[0] = machine->cpu.pipeline[1];
    machine->cpu.pipeline[1] = fetched[0];
    machine->cpu.retired_instructions++;
    run_result.instructions++;
}
```

A `GBL_CPU_UNIT_HLE_SWI` unit that schedules one sequential fetch and has no data slots falls into this branch, preserving the ISA and returning to the next instruction.

### Existing register/status effect commit

```c
/* Source: src/cpu.c:1048-1073 */
static void gbl_cpu_commit_effects(gbl_cpu_state *cpu,
                                   const gbl_cpu_unit *unit)
{
    for (index = 0u; index < unit->register_effect_count; ++index) {
        ...
        gbl_cpu_write_register_in_bank(cpu, effect->register_index,
                                       effect->bank_cpsr, value);
    }
    for (index = 0u; index < unit->status_effect_count; ++index) {
        ...
        *status = (*status & ~effect->mask) |
                  (effect->value & effect->mask);
    }
}
```

Use `gbl_cpu_add_literal_register_effect` (`src/cpu.c:389-408`) for r0/r1/r3 and a single status effect for Z. Do not write `cpu->cpsr` or `cpu->r0_7` directly.

### Existing time authority charge

```c
/* Source: src/bus.c:1194-1217 */
gbl_bus_result gbl_bus_internal(gbl_machine *machine, uint64_t cycles)
{
    ...
    const gbl_time_operation time_operation = {
        GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u, cycles
    };
    time_status = gbl_machine_prepare_operations(
        machine, &time_operation, 1u, &time_preview);
    ...
    gbl_machine_commit_time(machine, &time_preview);
    ...
}
```

Use this for the fixed `dispatch + per-unit` charge; it advances `master_cycles`, dispatches events, and keeps the unit preview consistent.

### Existing non-mutating read projection

```c
/* Source: include/gamebloke/gamebloke.h:928-933 */
bool gbl_bus_project_read(
    const gbl_machine *machine,
    const gbl_machine_time_preview *time_preview, uint32_t address,
    uint8_t width, gbl_bus_access_class sequence, gbl_bus_access_role role,
    uint32_t open_bus, gbl_bus_result *result_out,
    uint32_t *open_bus_out);
```

Prepare a zero-operation preview at the current time, then read source units with this helper. It returns the ROM tail/open-bus behavior and never mutates the machine.

### Existing no-BIOS test assertions (the control to keep green)

```c
/* Source: tests/cpu_test.c:868-890 (abridged) */
test_case(exact && result.termination == GBL_RUN_STOPPED &&
              result.reason == GBL_RUN_REASON_GUEST_STOP &&
              result.cycles == UINT64_C(15) &&
              result.instructions == UINT64_C(1) &&
              machine.cpu.stop_reason == GBL_CPU_STOP_SWI_NO_BIOS,
          "ARM SWI consumes its internal entry cycle and stops as guest");
test_case(machine.cpu.cpsr == UINT32_C(0xA0000093) &&
              machine.cpu.svc_r13_14[1] == UINT32_C(0x08000004) &&
              machine.cpu.spsr[2] == UINT32_C(0xA000001F),
          "ARM SWI saves old CPSR and current-plus-four in the SVC bank");
test_case(machine.cpu.execution_address == UINT32_C(0x00000008) &&
              !machine.cpu.pipeline[0].valid &&
              !machine.cpu.pipeline[1].valid &&
              machine.open_bus == UINT32_C(0xE3A0002A) &&
              machine.cpu.last_exception.kind == GBL_EXCEPTION_SWI,
          "ARM SWI selects vector PC without fetching absent handler bytes");
```

The Phase 46 no-BIOS control should reuse this image/budget and assert the same values with mask 0.

### Existing exception trace shape (the HLE trace must differ)

```c
/* Source: tests/cpu_test.c:12682-12700 (abridged) */
trace.count == 2u &&
trace_record_is(&records[0], 0u, 0u, GBL_TRACE_INSTRUCTION,
                UINT32_C(0x08000000), UINT32_C(0xEF000000), ...) &&
trace_record_is(&records[1], 1u, 1u, GBL_TRACE_EXCEPTION,
                UINT32_C(0x08000000), UINT32_C(0xEF000000), ...,
                GBL_EXCEPTION_SWI)
```

The HLE trace should contain the INSTRUCTION record and the next-instruction BUS fetch, and no EXCEPTION record.

### Existing runner stop classifier (both switches must be updated)

```c
/* Source: runner/run.c:1859-1889 (abridged) */
switch (machine->cpu.stop_reason) {
case GBL_CPU_STOP_RESET_NO_BIOS: name = "no-bios-reset"; break;
case GBL_CPU_STOP_UNDEFINED_NO_BIOS: name = "no-bios-undefined"; break;
case GBL_CPU_STOP_SWI_NO_BIOS: name = "no-bios-swi"; break;
...
case GBL_CPU_STOP_INTERNAL_ERROR: name = "internal-error"; break;
case GBL_CPU_STOP_NONE: name = "guest-stop"; break;
}
```

Add the two HLE cases here and in `gbl_cpu_stop_result` (`src/cpu.c:4053-4082`).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Execute a real BIOS image / fetch the BIOS vector for SWI | HLE service dispatch for a named subset under an opt-in profile | v14.0 milestone (2026-12-08) | No BIOS bytes; deterministic public-CI tests; the default `agb` v16 path is unchanged. |
| Treat ARM `SWI #0x0B` (`EF00000B`) as `CpuSet` | Use the upper 8 bits of the 24-bit comment (`EF0B0000`) | Phase 45 identity record (2026-12-08) | Correct service number; `EF00000B` becomes an unsupported-service control. |
| "r2 is destroyed" static note | Hardware audit reports r2 and CPSR preserved on tested paths; r3 = 0x170 | GBA BIOS Reference hardware audit | r2/flags preserved on successful transfers; Z set on abort. |
| Unspecified count/guard | Bits 0–20 count, bit 24 fill, bit 26 width; guard source start/end < 0x02000000 | GBATEK + GBA BIOS Reference | Deterministic control-word and guard matrix. |
| Unspecified overlap | Sequential unit order (project-selected) | This phase | A documented, testable overlap policy instead of accidental `memcpy` behavior. |

**Deprecated/outdated:**

- Routing HLE through the BIOS-none exception path: it enters SVC and stops at vector 8; HLE must not.
- Bus-quoted per-unit `CpuSet` costs: they contradict the locked fixed cycle policy and cannot fit the unit model.
- Claiming the untested 16-bit fill/32-bit copy register effects as hardware-qualified: the audit did not measure them.
- The stale doc sentences `docs/profile-agb-hle.md:44-47` and `docs/evidence-contract.md:484`: update or explicitly defer to Phase 49.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | 16-bit fill and 32-bit copy register effects follow the addressing-mode rule: 32-bit transfers advance r0/r1 (32-bit fill r0 += 4), 16-bit transfers leave r0/r1 unchanged. | Standard Stack / Pitfall 7 | The tests pin the wrong guest-visible register contract; a later hardware audit would require a behavior change and test updates. |
| A2 | Unaligned `CpuSet` accesses align down to the unit width (matching the project's ARM7 word/halfword alignment policy). | Pitfall 8 | A different policy (byte-wise copy or rotate) would produce different memory; the unaligned matrix would need rewriting. |
| A3 | Count 0 continues (no terminal stop) with Z set; the guard aborts terminally with Z set, at the SWI PC with 0 cycles/0 instructions and no memory writes. | Pitfall 5/6 | The stop PC/cycle and Z postcondition are guest-visible and pinned by tests; a different choice changes the result contract. |
| A4 | The supported `CpuSet` destination is memory regions (EWRAM/IWRAM/ROM/PRAM/VRAM/OAM); IO/unmapped destinations are a documented project-selected no-op. | Standard Stack / Don't Hand-Roll | A test or route that copies into IO would not see the hardware side effects; the evidence ceiling must state the limitation. |
| A5 | The cycle policy is a fixed dispatch overhead plus a per-unit cost (recommended starting point: 4 dispatch cycles; 1 cycle per 16-bit unit; 2 cycles per 32-bit unit). | Summary / Standard Stack | Exact constants are discretion; the formula and label are locked. A different table changes only the pinned cycle assertions. |
| A6 | The mask bit for `cpuset` is bit 0 (`GBL_HLE_SERVICE_CPUSET = 1u << 0`), with `GBL_HLE_SERVICE_MASK_ALL` covering defined services only. | Architecture Patterns | A different bit assignment changes the public mask macro and the runner mapping; it does not change dispatch semantics. |
| A7 | `gbl_machine_reset` clears the HLE mask, consistent with the input-timeline reset behavior; the runner sets the mask after init and does not reset. | Pitfall 11 | A test that resets after setting HLE would fall back to no-BIOS; a preserved-across-reset choice would need a different storage/clear rule. |
| A8 | The closed C table lives in a dedicated `src/hle_services.h` macro list (`X(name, swi, mask)`), read by both the core and the parity gate. | Pattern 5 | A table embedded in `src/cpu.c` is still valid but makes the parity gate's parsing more fragile. |
| A9 | The service identity and semantics are `secondary-source-qualified` (GBATEK + GBA BIOS Reference hardware audit), not primary-source-confirmed and not hardware-qualified. | Summary / State of the Art | Overstating the evidence would violate the project's evidence rules and the milestone ceiling. |
| A10 | The runner's `--profile` reader remains grammar-only; unknown `hle:` names leave HLE off rather than causing a runner refusal. | Pitfall 12 | A runner refusal would add a new result vocabulary; the safe mapping keeps the existing result shape. |

## Open Questions (RESOLVED)

1. **Guard/count-0 PC, cycle, and Z semantics**
   - What we know: the GBA BIOS Reference says count 0 returns with Z set and nothing transferred; the guard aborts with Z set; the project contract says "aborted transfer sets Z"; CONTEXT says count 0 is a no-op and adds a terminal `HLE_CPUSET_GUARD` stop.
   - What's unclear: whether the guard terminal stop should retire the SWI (PC = next instruction, dispatch cycles) or stop before execution (PC = SWI, 0 cycles/instructions); whether r3 is set on the abort paths.
   - Recommendation: count 0 continues with Z set and dispatch cycles; guard stops before execution at the SWI PC with 0 cycles/instructions and Z set; r3 = 0x170 only on successful transfers. Pin all three in the matrix. If the planner prefers retire-and-stop, document it and adjust the assertions.
   - **Resolved (D-04 / A3):** count 0 continues with Z set and dispatch cycles; the guard stops terminally at the SWI PC with 0 cycles/instructions, Z set, and no writes; r3 = 0x170 only on successful transfers.

2. **Register effects for the unmeasured combinations**
   - What we know: 16-bit copy leaves r0/r1/r2 unchanged; 32-bit fill advances r0 by 4 and r1 past the region; r3 = 0x170; r2/CPSR preserved on tested paths.
   - What's unclear: 16-bit fill and 32-bit copy were not individually measured; the page's "both" refers to the two named paths.
   - Recommendation: implement the addressing-mode rule in A1 and label the unmeasured combinations project-selected/secondary-source-qualified; add a comment citing the audit's open questions.
   - **Resolved (A1):** addressing-mode rule adopted; 16-bit fill and 32-bit copy are labelled project-selected/secondary-source-qualified.

3. **Unaligned policy**
   - What we know: the reference says 16-bit needs halfword alignment and 32-bit needs word alignment, with no explicit check; the ARM7TDMI forces alignment and misaligned use yields rotated/wrong data.
   - What's unclear: whether the HLE should align down, rotate, or byte-copy.
   - Recommendation: align down to the unit width, matching the CPU's existing ARM7 word/halfword policy (`src/cpu.c:1168-1183`); document it and pin the unaligned matrix.
   - **Resolved (A2):** align each access down to the unit width.

4. **Destination region scope**
   - What we know: the guard only checks the source; the Golden Sun route's destination is IWRAM; the test matrix can use EWRAM/IWRAM/ROM.
   - What's unclear: whether IO/VRAM/PRAM/OAM destinations need hardware side effects.
   - Recommendation: implement memory-region writes (EWRAM/IWRAM/ROM/PRAM/VRAM/OAM) and document IO/unmapped destinations as a project-selected no-op; keep the evidence ceiling explicit.
   - **Resolved (A4):** memory-region writes through a public non-timing region-write projector (EWRAM/IWRAM direct; PRAM/VRAM/OAM lane-projected); IO/unmapped destinations a project-selected no-op.

5. **Cycle constants**
   - What we know: the policy is fixed dispatch + per-unit; exact values are discretion.
   - What's unclear: the exact table.
   - Recommendation: start with 4 dispatch + 1/unit (16-bit) + 2/unit (32-bit); document the table near the seam and pin it in tests. The constants are cheap to retune later.
   - **Resolved (D-05 / A5):** 4 dispatch + 1 per 16-bit unit + 2 per 32-bit unit, project-selected.

6. **C table and parity-gate shape**
   - What we know: the locked decision is a hand-maintained C table plus a CMake parity gate.
   - What's unclear: the exact file/format and whether the gate is CMake or Python.
   - Recommendation: `src/hle_services.h` macro list + a Python unittest (`tests/gates/test_hle_parity.py`) registered in `ci_gates.cmake` for ci+hygiene; mutate copies for negative controls.
   - **Resolved (D-06 / A8):** `src/hle_services.h` X-macro list + `tests/gates/test_hle_parity.py` (`gates.hle.parity.unit`) registered in ci+hygiene.

7. **Determinism gate shape**
   - What we know: the existing `determinism.repeat.process` runs the runner twice and compares JSON/trace; it requires a fixture and positive cycles/instructions.
   - What's unclear: whether Phase 46 should add a tracked HLE-SWI fixture (Phase 47 scope) or use a core test binary.
   - Recommendation: add a `cpu_test hle.determinism` selector that builds the CpuSet image in memory and prints a deterministic digest; a small CMake gate runs the binary twice and compares. Phase 47 can add the runner-level owned-ROM twin.
   - **Resolved:** `cpu_test hle.determinism` selector prints a trace/cycles/mailbox digest, with a `hle.determinism.mutated` one-source-byte-flipped twin; a ci/asan CMake gate compares two fresh processes and asserts the mutation goes red.

8. **Documentation timing**
   - What we know: `docs/profile-agb-hle.md:44-47` and `docs/evidence-contract.md:484` become false after this phase.
   - What's unclear: whether Phase 46 or Phase 49 owns the edit.
   - Recommendation: include a small doc fix in Phase 46 so the checked-in narrative matches the shipped behavior; Phase 49 owns the final evidence-ceiling prose.
   - **Resolved:** Phase 46 edits the two stale doc sentences (`docs/profile-agb-hle.md`, `docs/evidence-contract.md`); Phase 49 owns the final evidence-ceiling prose.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CMake | Build/gate orchestration | ✓ | 4.4.3 (floor 3.25) | — |
| C compiler | Core/runner/tests | ✓ | Apple clang 21.0.0 | GCC if configured |
| CTest | Test execution | ✓ | 4.4.3 | — |
| Python 3 | Parity/determinism gates | ✓ | 3.15.2 | CMake-script gate (less robust parsing) |
| `build/ci` configure tree | Quick/full CTest runs | ✓ | `GBL_LANE=ci` | Re-run `cmake --preset ci` |
| ARM cross-toolchain | Not required for Phase 46 (Phase 47 owned ROM) | — | — | Phase 47's diagnostics lane provides it |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** none for this phase. The ARM cross-toolchain is intentionally out of scope; the core tests build their images in C.

## Validation Architecture

> `workflow.nyquist_validation` is `true` in `.planning/config.json`, so this section is required.

### Test Framework

| Property | Value |
|----------|-------|
| Framework | CTest/CMake with C test binaries (`cpu_test`, `runner_test`, `determinism_test`) and Python/CMake gates |
| Config file | `CMakeLists.txt`, `tests/core.cmake`, `tests/gates.cmake`, `tests/ci_gates.cmake`, `CMakePresets.json` |
| Quick run command | `cmake --build build/ci --target cpu_test runner_test && ctest --test-dir build/ci -R '^(cpu\.hle|runner\.unit|runner\.profile)$' --output-on-failure` |
| Full suite command | `cmake --workflow --preset ci` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| HLE-04 | ARM/Thumb dispatch by service number; condition-false no-op; unsupported named stop; correct return PC/ISA | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ❌ Wave 0 (new `hle` group in `tests/cpu_test.c`) |
| HLE-04 | Profile → mask mapping and stop classification | integration | `ctest --test-dir build/ci -R '^runner\.(unit|profile)$'` | ✅ existing files; add cases |
| HLE-05 | CpuSet copy/fill, 16/32-bit, count 0, guard, unaligned, ignored bits, overlap; register/mode effects | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ❌ Wave 0 (new `hle` group) |
| HLE-06 | No vector fetch, no SVC/SPSR/bank change, exact cycle policy; no-BIOS control unchanged | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ❌ Wave 0 (new `hle` group) |
| HLE-07 | Negative controls (HLE off, unknown SWI, guard writes nothing) | unit/integration | `ctest --test-dir build/ci -R '^(cpu\.hle|runner\.unit)$'` | ❌/✅ (new cases in existing files) |
| HLE-07 | Two fresh processes identical trace/cycles/mailbox | integration | `ctest --test-dir build/ci -R '^hle\.determinism$'` | ❌ Wave 0 (new gate) |
| HLE-07 | C table ↔ contract parity | gate | `ctest --test-dir build/ci -R '^hle\.parity'` | ❌ Wave 0 (new gate) |

### Sampling Rate

- **Per task commit:** the targeted quick command above (`cpu.hle`, `runner.unit`, `runner.profile`, the specific gate).
- **Per wave merge:** `ctest --test-dir build/ci --output-on-failure` (or the `ci` workflow).
- **Phase gate:** full `cmake --workflow --preset ci` green, plus `hygiene` for the parity gate and the no-BIOS control.

### Wave 0 Gaps

- [ ] `tests/cpu_test.c` — new `hle` group: dispatch, CpuSet matrix, register/mode, trace/cycle, no-BIOS control, determinism digest. Register the selector in `tests/core.cmake:428-434` and add `CPU_TEST_GROUP("hle", N, hle_functions)` in `tests/cpu_test.c:18180-18238`.
- [ ] `tests/runner_test.c` — new stop rows in `gbl_test_guest_stop_json_matrix` (`tests/runner_test.c:145-231`) and an in-process mask/mapping test.
- [ ] `tests/gates/test_hle_parity.py` — C table ↔ `contracts/hle-services.json`; register in `tests/ci_gates.cmake` for ci+hygiene; add inventory rows.
- [ ] `tests/gates/hle_determinism.cmake` — run the `cpu_test hle.determinism` selector twice and compare digests; add a mutation control.
- [ ] `src/hle_services.h` — closed hand-maintained service table (name, SWI, mask).
- [ ] Inventory updates: `tests/inventory/ci.txt`, `tests/inventory/asan.txt`, `tests/inventory/hygiene.txt` (sorted, exact labels).
- [ ] No framework install needed; CTest is present.

## Security Domain

> `security_enforcement` is `true` and `security_asvs_level` is `1` in `.planning/config.json`.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No authentication surface. |
| V3 Session Management | no | No sessions. |
| V4 Access Control | no | No access-control surface. |
| V5 Input Validation | yes | Validate the guest-controlled control word (count/width/fill/ignored bits), source/destination arithmetic, and the source guard before any memory effect; validate the host mask in the setter; map only known profile names. |
| V6 Cryptography | no | No cryptography. |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Out-of-bounds read/write from a guest address | Tampering / Information Disclosure | Region-mapped helpers with array masks (`src/bus.c:378-416`), ROM length checks (`src/bus.c:594-604`), and the source guard before writes. |
| 32-bit address/length wrap | Tampering | Compute `end = source + length` with unsigned wrap, check both source and end, and use wrap-safe unit increments. |
| Denial of service via a maximum 21-bit count | Denial of Service | The count is bounded at `0x1FFFFF`; the fixed cycle cost is preflighted before any work; a too-small budget returns TIMEOUT with no partial writes. |
| Contract/C-table drift enables an unintended service | Tampering | The parity gate compares name/SWI sets exactly; the contract remains the authority. |
| Unknown `hle:` profile name silently enables something | Tampering | The runner maps only exact known names; profile lint refuses unknown names for real profiles. |
| Stale mask after reset | Repudiation / Tampering | Reset clears the mask; tests assert the no-BIOS path resumes. |
| Copied BIOS/HLE code or bytes | (Rights, not STRIDE) | Original specification-based code; no Nintendo BIOS bytes, no BIOS file, no private content in public CI; do not copy mGBA/VBA-M/emibios code. |

## Recommended Implementation Sequence

1. **Public surface and mask storage.** Add `GBL_HLE_SERVICE_CPUSET`/`GBL_HLE_SERVICE_MASK_ALL`, append `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI = 17` and `GBL_CPU_STOP_HLE_CPUSET_GUARD = 18` after `GBL_CPU_STOP_HALT_DEADLOCK = 16`, and declare `gbl_machine_set_hle_services` next to the power-state seam (`include/gamebloke/gamebloke.h:598-616`, `:1001-1008`). Add the mask field to `gbl_machine` and clear it in `gbl_machine_clear_mutable_state` (`src/machine.c:5772-5863`). Implement the setter next to `gbl_machine_set_power_state` (`src/machine.c:5943-5954`). Add the stop cases to `gbl_cpu_stop_result` (`src/cpu.c:4053-4082`) and the runner classifier (`runner/run.c:1842-1894`).

2. **Closed service table and parity gate.** Create `src/hle_services.h` with the hand-maintained `(name, swi, mask)` list; include it in `src/cpu.c`. Add `tests/gates/test_hle_parity.py` comparing the list to `contracts/hle-services.json`; register it in `tests/ci_gates.cmake` for ci+hygiene and add the inventory rows.

3. **Decode dispatch.** Add a `gbl_cpu_dispatch_swi` helper; replace the two `gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI)` calls (`src/cpu.c:2500-2502`, `src/cpu.c:3196-3206`). Pass the mask into `gbl_cpu_decode_thumb` (signature change) and read `machine->hle_service_mask` in `gbl_cpu_decode`. Mask 0 must call the existing exception scheduler unchanged; a registered service schedules `GBL_CPU_UNIT_HLE_SWI` with a sequential fetch; otherwise schedule `GBL_CPU_UNIT_HLE_STOP` with `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI`.

4. **CpuSet plan and execution.** Add a `gbl_hle_plan` to `gbl_cpu_unit` and a `uint64_t` HLE internal-cycle field. Implement the plan function (count/width/fill, guard, register effects, Z) and the execute function (projected source reads, region writes, ascending unit order, fixed policy). Add the HLE internal cycles to `gbl_cpu_unit_cost`/`gbl_cpu_build_time_operations`/`gbl_cpu_preflight` and charge them once in the run loop before the memory effects and next fetch (`src/cpu.c:5282-5294`, `:5393`). Add `GBL_CPU_UNIT_HLE_STOP` to the terminal check (`src/cpu.c:5120-5133`); optionally set Z via a unit flag before stopping.

5. **Runner mapping.** Add a bounded `gbl_runner_hle_mask_from_provider` in `runner/run.c` (exact name match, unknown names ignored) and call the setter after machine init/ROM load (`runner/run.c:2218-2348`). Treat a setter failure as a harness failure with a stable reason. Add `runner.profile` cases: `owned-arm-swi.gba` + `hle:cpuset` → `unsupported-hle-swi`; no profile → `no-bios-swi`; `hle:unknown` → HLE off.

6. **Matrix, determinism, docs.** Add the `cpu.hle` group and the `hle.determinism` selector (`tests/cpu_test.c`, `tests/core.cmake`). Add the fresh-process gate (`tests/gates/hle_determinism.cmake`) and the inventory rows. Add the runner stop rows (`tests/runner_test.c:145-251`). Update the two stale doc sentences (`docs/profile-agb-hle.md:44-47`, `docs/evidence-contract.md:484`) or explicitly defer them to Phase 49.

## Sources

### Primary (HIGH confidence)

- `src/cpu.c` — decode, exception entry, unit cost, preflight, run loop, stop mapping (read this session; line ranges cited above).
- `src/machine.c` — init/reset, power-state setter, mutable-state clear (read this session).
- `src/bus.c` — read/write lane, region mapping, `gbl_bus_project_read`, `gbl_bus_internal` (read this session).
- `include/gamebloke/gamebloke.h` — stop enum, machine struct, power-state seam, bus APIs (read this session).
- `runner/run.c`, `runner/run.h` — profile reader, stop classifier, machine setup, run loop (read this session).
- `contracts/hle-services.json` — closed `cpuset` registry (read this session).
- `profiles/agb-hle.json` — `hle:cpuset` provider and `hle.services` (read this session).
- `tests/cpu_test.c`, `tests/runner_test.c`, `tests/gates/*`, `tests/core.cmake`, `tests/gates.cmake`, `tests/ci_gates.cmake`, `tests/inventory/*` — existing test/gate patterns (read this session).
- `cmake/CheckHleServices.cmake`, `cmake/CheckArmCoverage.cmake` — registry and pinned coverage gates (read this session).

### Secondary (MEDIUM confidence)

- [GBA BIOS Reference, SWI 0x0B CpuSet](https://retrointernals.github.io/gba-bios-reference/swi_0B_CpuSet/) — control word, guard, count-0 Z, partial register audit, alignment/overlap open questions. The project labels this `secondary-source-qualified`, not primary-source-confirmed.
- GBATEK BIOS Functions — cited by `45-SWI-0B-IDENTITY.md:33-34` for the "upper 8 bits of the ARM comment" rule. The fetched GBATEK index did not include the BIOS Functions section in the excerpt, so the project's identity record is the citation.

### Tertiary (LOW confidence)

- 16-bit fill and 32-bit copy register effects, unaligned policy, overlap policy, and the exact cycle constants: `[ASSUMED]`/project-selected. The GBA BIOS Reference explicitly lists overlap and the exact guard intent as open questions and does not measure the two missing register paths.

## Metadata

**Confidence breakdown:**

- Standard stack: HIGH — no new dependencies; toolchain verified this session.
- Architecture / integration points: HIGH — source files read this session with line citations.
- CpuSet specification semantics: MEDIUM — secondary-source-qualified hardware audit; the project's evidence ceiling applies.
- Register effects for unmeasured paths, unaligned/overlap policy, cycle constants: LOW — flagged as assumptions/project-selected.
- Pitfalls / hidden gates: HIGH — the pinned coverage/gate behavior was read from the current tree.

**Research date:** 2026-12-09
**Valid until:** 2027-01-08 (30 days; the GBA specification is stable, but the project tree and gate inventories are fast-moving).





