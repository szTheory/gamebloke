# Architecture Research — v15.0 First Visible Session

**Domain:** Game Boy Advance emulator core integration (HLE service batch + Libretro presentation)
**Researched:** 2026-12-09
**Confidence:** HIGH for the existing code paths (read directly); MEDIUM for the recommended IRQ/wait design (specification-based, project-selected semantics); LOW for anything claiming hardware equivalence.

## Scope

This document answers one integration question: how should the v15.0 HLE batch
(BIOS IRQ trampoline, `VBlankIntrWait`/`IntrWait`, `Halt`, `CpuFastSet`) and the
visible RetroArch session attach to the existing canonical machine without
forking the core or coupling it to host state?

The starting point is exact and verified:

- The canonical machine is one C17 core (`src/cpu.c`, `src/machine.c`) with
  decode-time HLE dispatch. v14.0 added `hle:cpuset` (SWI `0x0B`) with no SVC
  entry and no BIOS vector fetch (`src/cpu.c:2624-2654`).
- The profile-derived HLE mask is installed by the runner after ROM identity
  verification (`runner/run.c:2337-2350`) and is zero for every provider except
  the exact token `hle:cpuset` (`runner/run.c:474-484`).
- The next Golden Sun stop is `no-bios-irq` at PC `0x08006866` after 198,573
  cycles. That is an accepted IRQ exception, not an SWI
  (`.planning/workstreams/bios-less-service-path/milestones/v14.0-phases/48-golden-sun-route-replay-local-private/48-REPLAY.md`).
- The Libretro adapter already presents a complete 240x160 frame and samples ten
  logical buttons per frame, but it never installs an HLE mask
  (`adapters/libretro/gamebloke_libretro.c:424-563`, `:595-629`).

## Standard Architecture (current)

```
┌──────────────────────────────────────────────────────────────────────┐
│ Host adapters (no machine policy)                                    │
│  ┌────────────────────┐  ┌────────────────────┐  ┌────────────────┐  │
│  │ gamebloke-run      │  │ Libretro module    │  │ API v1         │  │
│  │ runner/main.c      │  │ adapters/libretro  │  │ src/api_v1.c   │  │
│  │ runner/run.c       │  │ frame+input+audio  │  │ BIOS-none only │  │
│  └─────────┬──────────┘  └─────────┬──────────┘  └───────┬────────┘  │
│            │ profile -> mask       │ no mask installed    │           │
├────────────┴───────────────────────┴──────────────────────┴───────────┤
│ Canonical machine (deterministic, no host clock/files/controllers)    │
│  ┌────────────────────────────────────────────────────────────────┐   │
│  │ src/machine.c  shared time/event path, PPU, DMA, audio, IRQ/IF │   │
│  └───────────────────────────────┬────────────────────────────────┘   │
│  ┌───────────────────────────────┴────────────────────────────────┐   │
│  │ src/cpu.c  decode -> plan -> preflight -> execute -> commit    │   │
│  │   SWI dispatch (mask-gated)  IRQ sampling/entry  HALT wait     │   │
│  │   HLE unit kind              exception stop      power state   │   │
│  └────────────────────────────────────────────────────────────────┘   │
├──────────────────────────────────────────────────────────────────────┤
│ Contracts / evidence (build-time, not runtime)                       │
│  contracts/hle-services.json  profiles/agb.json  profiles/agb-hle.json│
│  cmake/CheckHleServices.cmake cmake/CheckProfile.cmake runner/result.c│
└──────────────────────────────────────────────────────────────────────┘
```

### Component responsibilities

| Component | Owns | Must not own |
|---|---|---|
| `src/cpu.c` | Instruction decode/execute, exception planning, HLE unit planning/execution, IRQ eligibility/entry, HALT wait | Host clocks, files, controllers, presentation |
| `src/machine.c` | Shared master-cycle path, IF/IE/IME registers, power state, PPU events, DMA, audio, the HLE mask setter | Profile parsing, service identity |
| `runner/run.c` | Profile -> provider string -> HLE mask; ROM identity verification; result assembly | Machine policy, service semantics |
| `runner/result.c` | Result/claim/observation serialization; `bios_provider` from the profile | Deciding what a service does |
| `adapters/libretro/*` | Frame pacing, XRGB8888 conversion, input sampling, audio queue | Machine policy, HLE mask policy (must be explicit config) |
| `contracts/hle-services.json` + `cmake/CheckHleServices.cmake` | Closed service registry and parity gate | Runtime behavior |
| `profiles/agb-hle.json` + `docs/profile-agb-hle.md` | Opt-in HLE profile and its narrative | The `agb` v16 profile |

## Why the IRQ path currently stops at `no-bios-irq`

The path is short and exact:

1. At an instruction boundary, the run loop samples IF, IE, IME, and CPSR.I
   (`src/cpu.c:5372-5397`). When `IF & IE != 0`, `IME=1`, and `CPSR.I=0`, it
   sets `accepted`.
2. On acceptance it schedules `GBL_EXCEPTION_IRQ` (`src/cpu.c:5398-5409`) and
   marks the unit asynchronous.
3. The exception unit is executed by `gbl_cpu_enter_exception`
   (`src/cpu.c:5516-5593`). `gbl_cpu_prepare_exception` gives IRQ mode, vector
   `24` (`0x18`), and `LR = next + 4` (`src/cpu.c:668-676`).
4. `gbl_cpu_enter_exception` switches to IRQ mode, saves SPSR, sets
   `LR_irq`, points PC at the vector, and then sets
   `cpu->stopped = true; cpu->stop_reason = GBL_CPU_STOP_IRQ_NO_BIOS`
   (`src/cpu.c:797-820`). The run loop reports `GUEST_STOP` and the runner names
   `no-bios-irq` (`runner/run.c:1883`).

So the stop is not a missing instruction and not a missing vector fetch error.
It is a deliberate "there is no BIOS at `0x18`" policy. The HLE trampoline must
replace only the "stop after entry" step, and must leave the mask-0 path
byte-identical.

## Recommended integration design

### 1. Registry, mask, and profile (foundation; no behavior change)

The v14 closed registry is intentionally narrow: one service, one SWI, one
schema (`contracts/hle-services.json`, `cmake/CheckHleServices.cmake:33-42`),
and one hand-maintained mirror (`src/hle_services.h:12-14`). Extending it is a
deliberate contract change, not a side effect.

Recommended changes:

- **Registry schema `gamebloke.hle-services/2`.** Add a `kind` field
  (`swi` or `irq`). SWI services keep `swi` and `encodings`; the IRQ trampoline
  has `vector: 24` and no SWI. Keep `identity_basis`, `identity_sources`, and
  `evidence_ceiling` per service. `cpuset` keeps its current fields.
- **Service set.** `cpuset` (0x0B), `cpufastset` (0x0C), `halt` (0x02),
  `intrwait` (0x04), `vblankintrwait` (0x05), and `irq` (vector 0x18). Thumb
  encodings are `DF0B`, `DF0C`, `DF02`, `DF04`, `DF05`; ARM encodings are
  `EF0B0000`, `EF0C0000`, `EF020000`, `EF040000`, `EF050000`.
- **Mask bits.** Append after the existing bit 0:
  `GBL_HLE_SERVICE_CPUSET = 1<<0`, `GBL_HLE_SERVICE_CPUFASTSET = 1<<1`,
  `GBL_HLE_SERVICE_HALT = 1<<2`, `GBL_HLE_SERVICE_INTRWAIT = 1<<3`,
  `GBL_HLE_SERVICE_VBLANKINTRWAIT = 1<<4`, `GBL_HLE_SERVICE_IRQ = 1<<5`, and
  extend `GBL_HLE_SERVICE_MASK_ALL` (`include/gamebloke/gamebloke.h:620-624`).
  Append, never renumber; the mask is host configuration, not guest state.
- **Registry table.** Extend the `X(name, swi, mask_bit)` macro to carry a
  service kind or add a second `X_IRQ(name, mask_bit)` row. Keep the table
  hand-maintained and parity-gated; do not generate it from JSON at build time.
- **Profile.** `profiles/agb-hle.json` moves to `profile_version: 2` and
  declares `bios_provider` as the full list, for example
  `hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`, with
  `hle.services` exactly matching. `contract_version` stays 16. Leave
  `profiles/agb.json` v16 and its ~17 pins untouched. Update
  `docs/profile-agb-hle.md` in lockstep; the doc-sync gate
  (`cmake/CheckProfile.cmake:3216-3263`) fails otherwise.
- **Runner mapping.** Replace the exact `strcmp(provider, "hle:cpuset")` in
  `gbl_runner_hle_mask_from_provider` (`runner/run.c:479-484`) with a bounded
  parser over the `hle:` list that maps each name to its bit. Unknown names
  must leave the bit off and should be refused by profile lint before the run.
  `none`, `project-stub`, empty, and any non-`hle:` form still yield mask 0.
- **Setter.** `gbl_machine_set_hle_services` already refuses bits outside
  `MASK_ALL` (`src/machine.c:5957-5967`); only `MASK_ALL` changes. Clear the
  mask in reset (`src/machine.c:5779`), as today.

**Byte-identical control:** every new branch must start with the current
`machine->hle_service_mask == 0` check and fall through to the existing path.
Add a negative control that runs the Golden Sun-like IRQ scenario with mask 0
and compares the result/trace bytes to the v14 behavior.

### 2. IRQ trampoline (the critical path)

The cleanest fit with the existing architecture is an **asynchronous HLE IRQ
entry unit plus a trampoline return sentinel**, not a synthetic BIOS code page
and not a second core.

**Entry.** In the boundary-IRQ block (`src/cpu.c:5395-5410`):

- If `(machine->hle_service_mask & GBL_HLE_SERVICE_IRQ) == 0`, keep
  `gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_IRQ)` exactly as today.
- Otherwise schedule `GBL_CPU_UNIT_HLE_IRQ`, carry the pending mask
  (`IF & IE & 0x3FFF`), the handler pointer from `0x03007FFC`, and the
  interrupted `next_instruction_address`. Keep `unit.asynchronous = true` so
  the IRQ observation still records `sampled`, `accepted`, and `entered`.

**Execution.** Reuse `gbl_cpu_prepare_exception` for the IRQ plan (mode, SPSR
index, `LR = next + 4`), but commit it through a new "continue" path instead of
`gbl_cpu_enter_exception`'s stop:

1. Charge the project-selected entry cost through `gbl_bus_internal`, exactly
   once.
2. Switch to IRQ mode, save CPSR to SPSR_irq, set `LR_irq = next + 4`.
3. Push `{r0-r3,r12,lr}` onto the IRQ stack using the normal bus write path.
   These are guest-visible writes; the trampoline frame is real guest memory.
4. Compute `pending = IF & IE & 0x3FFF`, write it to `0x03007FF8` (BIOS IRQ
   flags), and acknowledge it by writing `pending` to `0x04000202` (IF).
5. Read the user handler pointer at `0x03007FFC`.
   - Nonzero: set `LR_irq` to a reserved HLE return sentinel, set
     `execution_address` to the handler, clear the pipeline, and set
     `irq_trampoline_active = true`.
   - Zero: run the epilogue immediately.
6. Do not retire a guest instruction for the entry (it is asynchronous), but
   record `irq_observation.entered = true` and `entry_cycle` as today.

**Return.** Reserve a small sentinel range outside the valid bus map (or a
single dedicated address) and check it at the top of the run loop before
`gbl_cpu_decode`/fetch. When
`irq_trampoline_active && execution_address` is in the sentinel range:

1. Pop `{r0-r3,r12,lr}` from the IRQ stack.
2. Restore CPSR from SPSR_irq.
3. Set `execution_address = LR_irq - 4` (the interrupted instruction), clear the
   pipeline, and clear `irq_trampoline_active`.

This mirrors the BIOS `SUBS PC, LR, #4` epilogue and keeps the handler running
as ordinary interpreted guest code. It works for `BX LR`, `POP {pc}`, and
`LDMFD sp!, {...,pc}` because the loaded return value is the sentinel we placed
in `LR`. Recognize `sentinel` and `sentinel - 4` to tolerate a handler that
uses `SUBS PC, LR, #4` as its own return. Gate every sentinel check on the IRQ
HLE bit so mask 0 is untouched.

**Alternative considered:** execute an authored trampoline page in a reserved
internal HLE address range. Rejected for v15 because it adds a synthetic memory
region, bus-map exceptions, and fetch behavior that the existing model does not
have. The sentinel path keeps "no BIOS vector fetch" true and reuses the
existing exception plan.

**Handler mode.** The real BIOS calls the user handler in IRQ mode with the IRQ
stack. Match that. Document it as project-selected where secondary sources
disagree; do not claim hardware IRQ latency or silicon ordering.

### 3. `Halt`, `IntrWait`, `VBlankIntrWait`

These are SWI services, so they reuse the existing decode-time dispatch
(`gbl_cpu_dispatch_swi`) and the HLE unit commit path. They differ from
`cpuset` in that their effect is a power-state transition, not a memory copy.

Refactor `gbl_cpu_dispatch_swi` so it selects a per-service planner instead of
hardcoding `gbl_cpu_hle_plan_cpuset` (`src/cpu.c:2636-2649`). Keep the `cpuset`
planner and executor unchanged. Add a small `hle_operation` tag to the plan.

**`Halt` (SWI 0x02).** Plan a dispatch unit that schedules the sequential fetch
after the SWI and charges the dispatch cost. At execute time set
`machine->power_state = GBL_MACHINE_POWER_HALTED` and record that the wake
condition is `IF & IE`, independent of IME and CPSR.I (the profile already
states this: `irq_input_power_policy.halt_wake_mask_independent`). The existing
`gbl_cpu_wait_halted` (`src/cpu.c:4885-4990`) already implements exactly that
wake condition, so no new wait loop is needed. Preserve the caller's CPSR.I; a
direct `Halt` from user code normally allows the IRQ trampoline to run on wake.

**`IntrWait` (SWI 0x04).** Read `r0` (discard) and `r1` (flags). Validate
`flags & 0x3FFF`; zero or out-of-range flags are a terminal HLE stop with a new
named reason. Plan:
- if `discard != 0`, clear the requested IF bits (write 1s to `0x04000202`);
- if `discard == 0` and `IF & flags != 0`, return immediately without halting;
- set `IE |= flags` (`0x04000200`) and `IME = 1` (`0x04000208`);
- model the BIOS SWI-handler context by setting `CPSR.I = 1` for the wait, and
  restore it after wake (this is the main semantic decision; document it);
- set `power_state = HALTED` and record `wait_active` and `wait_flags`.

**`VBlankIntrWait` (SWI 0x05).** Same as `IntrWait` with `discard = 1` and
`flags = 1` (VBlank).

**Completion.** Add a "pending HLE wait completion" check after the halted
branch and before IRQ sampling. When `wait_active && power_state == RUNNING`,
clear the `wait_flags` bits in IF, restore `CPSR.I`, clear `wait_active`, and
continue. This is a deterministic machine action, not a guest instruction.
Because the model sets `CPSR.I = 1` during the wait, the IRQ is not taken
during `IntrWait`; that matches the BIOS handler context and means the user IRQ
handler does not run during the wait. If the project instead chooses to allow
the IRQ, the trampoline runs first and the completion runs after; either choice
must be documented and tested. `Halt` does not use this completion; it resumes
after the SWI and lets the normal IRQ path run.

**Cycle accounting.** Charge the SWI dispatch once (as `cpuset` does), the wait
elapsed cycles through the existing `gbl_cpu_wait_halted` path
(`run_result.wait_cycles`), and the IRQ entry once. Add a determinism test that
checks the `time.cycles` sum (CPU bus + internal + wait + DMA) is unchanged by
the HLE split.

### 4. `CpuFastSet` (SWI 0x0C)

Reuse the `cpuset` transfer engine (`src/cpu.c:2542-2622`, `:5004-5085`) with a
service-specific plan:

- `count = r2 & 0x1FFFFF` (units are 32-bit words), `fill = bit 24`,
  width is always 32-bit.
- Guard the source start and source end against `0x02000000` before any write,
  exactly like `cpuset`.
- Count 0 is a continuing no-op.
- Return/register effects are service-specific. `CpuSet` currently sets
  `r3 = 0x170` and advances `r0`/`r1` for 32-bit transfers; do not silently
  reuse that for `CpuFastSet`. Add a `service` discriminator to the plan and
  keep each service's documented/project-selected return behavior separate.
- Keep the per-word cycle policy project-selected and label it as such.

### 5. Libretro adapter and visible session

The adapter is already the right shape: one canonical machine, frame-paced
`gbl_cpu_run`, complete-frame copy to XRGB8888, ten-button sampling, and a
bounded audio queue (`adapters/libretro/gamebloke_libretro.c:424-563`). It does
not install an HLE mask, so it cannot reach Golden Sun past `no-bios-irq`.

Recommended adapter change (no core fork):

- Add a **runtime core option** `gamebloke_hle` with values `none` (default) and
  `agb-hle`. Advertise it with `RETRO_ENVIRONMENT_SET_CORE_OPTIONS` (or the V2
  call) in `retro_set_environment`, and set `core_options = "true"` in
  `gamebloke_libretro.info`.
- In `retro_load_game`, after `gbl_machine_reset` and `gbl_load_rom`, read the
  option with `RETRO_ENVIRONMENT_GET_VARIABLE` and call
  `gbl_machine_set_hle_services` with the corresponding mask before the first
  `retro_run`. A refusal destroys the machine and returns `false`.
- Keep `none` as the default so the v7/v8 diagnostic and its evidence are
  unchanged. The visible session sets `agb-hle` in RetroArch.
- Add a one-line diagnostic log naming the active provider and the
  frame-delivery/input state. Keep it an observation, not a compatibility or
  playability claim.

No changes are needed to frame pacing, XRGB8888 conversion, input mapping, or
the audio queue. The existing `retro_run` already:
- advances to the next 280,896-cycle frame deadline;
- treats `GBL_RUN_TIMEOUT` as normal progress and only reports
  `GBL_RUN_STOPPED` as terminal;
- copies a frame only when `ppu.capture_state == VALID` and all 160 rows are
  present;
- sends a duplicate frame only when the frontend advertises `GET_CAN_DUPE`.

That is exactly the presentation contract the milestone needs. The risk is
guest progress, not presentation plumbing: if the game hits another unsupported
service, the adapter logs the stop and keeps the last frame. The milestone must
record that as the next stop rather than claim a visible session.

**Do not** compile a second module variant with a different mask. One module,
one runtime option, one core.

### 6. Evidence and result contract

- `runner/result.c` already serializes `claim.bios_provider` from the profile
  (`runner/result.c:1854-1859`); no hardcoded `"none"` remains for the runner.
  The provider grammar already accepts a comma-separated `hle:` list
  (`docs/evidence-contract.md:49-72`). The profile closure and the registry
  parity gate are the enforcement points.
- Reuse the existing `semantic` mailbox and `phase8` IRQ observation for
  synthetic service fixtures:
  - `CpuFastSet`: mailbox asserts copy/fill bytes and register effects.
  - `Halt`/`IntrWait`: mailbox asserts wake cycle, IF clear, IE/IME values, and
    no-deadlock / budget behavior.
  - IRQ trampoline: a synthetic ROM sets IE/IME, arms a timer IRQ, installs a
    handler at `0x03007FFC` that writes a mailbox and returns via `BX LR`;
    assert mailbox PASS and that execution resumed at the interrupted
    instruction.
- If a machine-readable trampoline observation is required, add it as an
  additive `phase8` extension with its own model id and validator reason codes.
  Otherwise reuse `irq_observation.entered` and the trace exception record.
  Do not silently widen the existing model without a version bump.
- Add `contracts/hle-evidence.json` entries and owned synthetic ROM rows to
  `tests/fixtures/manifest.json`. Golden Sun stays local/private and is never a
  CI fixture.

## Data-flow changes

```
profiles/agb-hle.json (v2)
  bios_provider = "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq"
        │
        ▼
runner/run.c  gbl_runner_read_profile -> provider string
        │
        ▼
runner/run.c  gbl_runner_hle_mask_from_provider -> mask bits
        │  (after gbl_load_rom identity verification)
        ▼
src/machine.c gbl_machine_set_hle_services -> machine->hle_service_mask
        │
        ├── SWI path: src/cpu.c gbl_cpu_dispatch_swi
        │     cpuset / cpufastset -> HLE unit with memory effects
        │     halt / intrwait / vblankintrwait -> HLE unit with power effect
        │     unregistered SWI -> terminal HLE stop (unchanged)
        │
        └── IRQ path: src/cpu.c boundary sample
              mask bit 0 -> GBL_EXCEPTION_IRQ -> stop no-bios-irq (unchanged)
              mask bit set -> GBL_CPU_UNIT_HLE_IRQ
                    -> push frame, ack IF, call [0x03007FFC]
                    -> handler runs
                    -> sentinel return -> pop frame, restore, resume LR-4
```

Host data flow is unchanged: the Libretro adapter reads the core option once at
load time, then only touches the machine through `gbl_cpu_run`,
`gbl_machine_set_input_timeline`, and the frame/audio observation paths.

## New vs modified components

**New**

| Path | Purpose |
|---|---|
| `src/hle_irq.c` / `.h` (or a clearly bounded `src/cpu.c` section) | IRQ trampoline entry/return state machine and sentinel handling |
| `src/hle_wait.c` (or `src/cpu.c` section) | `Halt`, `IntrWait`, `VBlankIntrWait` planners/completions |
| `tests/hle_irq_test.c` | Synthetic IRQ entry/return, mask-0 negative control, handler-return variants |
| `tests/hle_wait_test.c` | Wake, IF clear, IME/CPSR independence, deadlock, budget |
| `tests/hle_cpufastset_test.c` | Copy/fill/guard/width/count/register behavior |
| `tests/fixtures/owned-hle-*.gba` rows in `tests/fixtures/manifest.json` | Public-CI owned synthetic service fixtures |
| `docs/v15.0-evidence-ceiling.md` | Milestone ceiling statement |
| `contracts/hle-services.json` schema 2 content | Closed registry extension |

**Modified**

| Path | Change |
|---|---|
| `src/hle_services.h` | Service table and mask bits |
| `include/gamebloke/gamebloke.h` | Mask bits, appended stop reasons, optional IRQ observation fields, trampoline/wait state in `gbl_machine` |
| `src/cpu.c` | Per-service SWI planner dispatch; IRQ acceptance branch; HLE IRQ entry/return; wait completion; `CpuFastSet` plan/execute |
| `src/machine.c` | `MASK_ALL`, reset clear, any IF/IE/IME helper the HLE path needs |
| `runner/run.c` | `hle:` list -> mask parser; refusal tests |
| `runner/run.h` | Provider/mask declaration |
| `runner/result.c` | Only if a new observation is added; `bios_provider` is already profile-driven |
| `cmake/CheckHleServices.cmake` | Schema 2, closed set, per-service identity/ceiling checks |
| `cmake/CheckProfile.cmake` | Registry closure for the new names (logic already exists) |
| `profiles/agb-hle.json` | `profile_version: 2`, full provider/service list |
| `docs/profile-agb-hle.md` | Narrative sync with the profile |
| `docs/evidence-contract.md`, `docs/core-api-v1.md` | Document the extended mask/services and the API's unchanged BIOS-none boundary |
| `contracts/hle-evidence.json` | New fixture/check entries |
| `adapters/libretro/gamebloke_libretro.c` | Core option, mask install at load, diagnostic marker |
| `adapters/libretro/gamebloke_libretro.info` | `core_options = "true"` |
| `CMakeLists.txt` | New tests, gates, and lane wiring |
| `tests/ci_gates.cmake`, `tests/inventory/*`, `cmake/CiJobBudgets.json` | Gate registration and budgets |

## Patterns to follow

### Pattern 1: Plan at decode, execute at commit

**What:** The existing HLE path plans the guard, count, and cycle cost before
any memory effect, then commits effects in the normal unit path.
**When:** Every new SWI service and the IRQ entry.
**Trade-off:** More plan fields, but no partial effects on refusal and one
deterministic cycle charge.

### Pattern 2: One wait path, one IRQ path

**What:** `Halt` and `IntrWait` reuse `gbl_cpu_wait_halted`; the IRQ trampoline
reuses `gbl_cpu_prepare_exception` and the boundary sampling.
**When:** All wait/IRQ work.
**Trade-off:** The wait loop must distinguish "wake and resume" from "wake,
service IRQ, then complete the SWI"; a small `wait_active` flag handles it.

### Pattern 3: Host configuration is a mask, never a core fork

**What:** The profile/runner/adapter all reduce to `machine->hle_service_mask`.
**When:** Runner and Libretro.
**Trade-off:** The adapter needs a core option; it does not need a second build.

## Anti-patterns to avoid

| Anti-pattern | Why bad | Instead |
|---|---|---|
| A second emulator core or a compile-time HLE variant | Violates "one canonical machine"; doubles test/evidence surface | One module, runtime mask/core option |
| Executing a synthetic BIOS code page in a fake memory region | Adds bus-map exceptions and fetch semantics the model does not have | Asynchronous HLE unit + sentinel return |
| Letting the Libretro adapter read files/clocks/profiles directly | Couples machine behavior to host state | Core option -> mask at load; machine stays host-free |
| Hardcoding `"hle:cpuset"` in the runner | Blocks every new service | Parse the `hle:` list into mask bits |
| Changing `profiles/agb.json` or its version | Invalidates ~17 pins and the v14 evidence | Add `agb-hle` v2 |
| Silently widening `phase8`/`result/1` | Breaks the evidence contract | Additive extension with a new model id + validator controls |
| Copying HLE code from mGBA/VBA-M/emibios | License and rights violation | Original, specification-based code; cite sources only |

## Scalability / evidence considerations

| Concern | Small (synthetic fixtures) | Medium (local Golden Sun) | Large (RetroArch visible session) |
|---|---|---|---|
| Service coverage | Per-service owned ROMs, public CI | `agb-hle` v2 replay, local-only | Same profile, human-visible |
| IRQ trampoline | Timer IRQ + mailbox handler | Game's real handler at `0x03007FFC` | Same, with frame/input observation |
| Wait services | Synthetic Halt/IntrWait wake tests | Game's VBlank loop | Frame pacing via adapter deadline |
| Evidence | Mailbox PASS/FAIL, determinism | Next-stop record, frame validity | Human observation, no automated claim |
| Failure mode | Named HLE stop | Next stop recorded, stop | Adapter logs stop, keeps last frame |

## Suggested build order

Dependencies are strict; parallel where noted.

1. **Contract, registry, profile, mask plumbing.**
   Schema 2, table, mask bits, runner parser, `agb-hle` v2, narrative, refusal
   and parity gates. No behavior change; mask 0 byte-identical.
   *Depends on:* nothing. *Unblocks:* everything.
2. **IRQ trampoline.**
   `GBL_CPU_UNIT_HLE_IRQ`, entry effects, handler call, sentinel return,
   mask-0 negative control, determinism.
   *Depends on:* 1. *Unblocks:* the named `no-bios-irq` stop and wait-service
   interaction.
3. **Wait services (`Halt`, `IntrWait`, `VBlankIntrWait`).**
   Power effects, wait completion, IF/IE/IME, CPSR.I policy, deadlock/budget.
   *Depends on:* 1, 2.
4. **`CpuFastSet`.**
   Registry entry, planner, transfer-engine reuse, guard/return behavior.
   *Depends on:* 1. *Parallel with:* 3.
5. **Runner/result/evidence integration.**
   Provider list, owned synthetic ROMs, `hle-evidence.json`, CI gates,
   installed-consumer check.
   *Depends on:* 2, 3, 4.
6. **Local Golden Sun replay.**
   Fresh-state timed input under `agb-hle` v2; record loader admission, next
   stop, frame validity, save access, and presentation separately. Local-only.
   *Depends on:* 2, 3, 4.
7. **Libretro adapter and visible session.**
   Core option, mask install, diagnostic marker; real RetroArch session with a
   valid frame and input response. Human-visible gate.
   *Depends on:* 2, 3, 4, 5.
8. **Independent lanes (parallel after 5).**
   Post-fix re-profile (characterization only), jsmolka local pass-count lane,
   libfuturo BGR555->RGB24 shim against the archived Phase 21 proof bytes.
   *Depends on:* 1, 5 for the runner/profile; not on 7.
9. **Evidence, CI, close-out.**
   Docs, ceiling, gates, hygiene, diagnostics, audit. No tag or release.
   *Depends on:* all.

**Why this order:** the registry/mask is the shared seam; the IRQ trampoline is
the actual named blocker; the wait services are the game's next likely calls
once IRQs work; `CpuFastSet` is independent and can land in parallel; evidence
must exist before the local replay and the human session; the visible session is
last because it is a human gate over the whole batch, not a separate core
feature. The independent lanes do not change the core and should not block the
critical path.

## Phase-specific warnings

| Phase topic | Likely pitfall | Mitigation |
|---|---|---|
| Registry extension | Schema/parity gate still pins only `cpuset` and SWI 11 | Update `CheckHleServices.cmake` and the table together; add negative controls for unknown/duplicate/empty names |
| IRQ entry | Handler return is not detected, or the sentinel collides with real memory | Dedicated sentinel range outside the bus map; test `BX LR`, `POP {pc}`, `SUBS PC,LR,#4` |
| IRQ entry | Handler runs in the wrong mode/stack | Match IRQ mode and IRQ stack; document as project-selected |
| IRQ entry | IF is acknowledged twice or not at all | Ack once in the entry, record the acked mask, test handler visibility |
| Wait services | `IntrWait` takes an IRQ the BIOS would mask | Set `CPSR.I=1` for the wait and restore after; document the choice |
| Wait services | Double-counted wait/entry cycles | Charge dispatch, wait, and entry once each; determinism test on `time.cycles` |
| Wait services | Deadlock misreported | Reuse `gbl_cpu_wait_halted`; test no-live-event and budget horizons |
| CpuFastSet | Copying `CpuSet`'s `r3=0x170` return blindly | Service-specific return policy; cite or label project-selected |
| Mask plumbing | An unknown `hle:` name silently enables nothing or the wrong bit | Parser refuses unknown names; profile lint is the first gate |
| Mask 0 | New branches change the no-BIOS path | Gate every branch on mask 0; byte-compare the control trace/result |
| Libretro | Enabling HLE by default breaks the v8 diagnostic | Default `none`; explicit core option |
| Libretro | A new stop is mistaken for a visible session | Log the stop; record it as the next stop; do not claim playability |
| Result contract | Adding fields to `phase8` without a model bump | Additive extension + validator + negative controls |
| Rights | Copying HLE from another emulator or using BIOS bytes | Original specification-based code; no BIOS bytes; Golden Sun local-only |

## Confidence assessment

| Area | Confidence | Reason |
|---|---|---|
| Current IRQ stop path | HIGH | Read directly in `src/cpu.c` and confirmed by the Phase 48 replay record |
| HLE dispatch/mask plumbing | HIGH | Read directly in `src/cpu.c`, `src/machine.c`, `runner/run.c` |
| IRQ trampoline design | MEDIUM | Specification-based; sentinel-return and handler-mode choices are project-selected |
| Wait service semantics | MEDIUM | GBATEK/BIOS behavior is secondary-source-qualified; CPSR.I/IME choice needs a recorded decision |
| `CpuFastSet` | MEDIUM | SWI number/encoding are stable; return/register details are secondary-source-qualified |
| Libretro presentation | HIGH | Adapter already presents valid frames and input; only the mask option is missing |
| Visible session outcome | LOW | Depends on Golden Sun's next service and the PPU mode; not guaranteed by this batch |

## Sources

- Repository (primary, read directly): `src/cpu.c`, `src/machine.c`,
  `src/hle_services.h`, `include/gamebloke/gamebloke.h`, `runner/run.c`,
  `runner/result.c`, `adapters/libretro/gamebloke_libretro.c`,
  `contracts/hle-services.json`, `contracts/hle-evidence.json`,
  `cmake/CheckHleServices.cmake`, `cmake/CheckProfile.cmake`,
  `profiles/agb.json`, `profiles/agb-hle.json`.
- `docs/evidence-contract.md`, `docs/profile-agb-hle.md`,
  `docs/core-api-v1.md`, `docs/v14.0-evidence-ceiling.md`.
- Phase 48 replay record:
  `.planning/workstreams/bios-less-service-path/milestones/v14.0-phases/48-golden-sun-route-replay-local-private/48-REPLAY.md`.
- Phase 46 research/context:
  `.planning/workstreams/bios-less-service-path/milestones/v14.0-phases/46-hle-dispatch-and-cpuset/46-RESEARCH.md`.
- GBATEK BIOS functions and SWI numbering (secondary/community):
  <https://problemkaputt.de/gbatek.htm>.
- GBA BIOS Reference, SWI 0x0B (secondary):
  <https://retrointernals.github.io/gba-bios-reference/swi_0B_CpuSet/>.
- ARM7TDMI TRM DDI 0210C (exception entry/return):
  <https://documentation-service.arm.com/static/5e8e1323fd977155116a3129>.
- Nintendo AGB Programming Manual v1.1 (IRQ/power/display sections; cited, not
  reproduced): <https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf>.
