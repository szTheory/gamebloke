# Phase 50: Contract, Registry, Profile, and HLE Boot State - Research

**Researched:** 2026-12-09
**Domain:** Closed HLE service registry schema, profile closure, runner provider parsing, and project-selected machine boot state
**Confidence:** HIGH for the existing seam and the pins that must move together; MEDIUM for the boot-state application seam and the per-service dispatch identity choice

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Registry schema and service set
- Bump `contracts/hle-services.json` to schema `gamebloke.hle-services/2` with an explicit per-service `kind` (`swi` | `irq`). The closed set is `cpuset` (`swi: 11`, existing `DF0B` / `EF0B0000`), `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, and `irq` (`kind: "irq"`, no SWI number). — **Reversibility:** costly — the schema is pinned by `cmake/CheckHleServices.cmake`, the profile closure, and the registry-to-contract parity gate; changing it later needs coordinated updates to all three.
- Do not invent a fake SWI number for the IRQ trampoline; it is `kind: "irq"`. — **Reversibility:** one-way — a fake SWI would become a published contract that later services could depend on.
- Unknown, empty, duplicate, or misspelled service names are refused at profile time with a stable reason. — **Reversibility:** reversible — validation logic only.
- Append mask bits after the existing `cpuset` bit 0 in this order: `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, `irq`; update `MASK_ALL` and the per-service pins. — **Reversibility:** costly — the mask is part of the result contract and the runner/provider mapping.

#### Runner provider list and mask
- Replace the exact `hle:cpuset` string compare in `gbl_runner_hle_mask_from_provider` with a bounded comma-separated provider list parser; unknown or malformed tokens refuse the run with a stable result. — **Reversibility:** costly — the runner result contract is observed by consumers.
- The mask-0 no-BIOS path must stay byte-identical. — **Reversibility:** reversible — enforced by a negative-control test.

#### Profile v2 and boot state
- Bump `profiles/agb-hle.json` to `profile_version: 2`, keep `contract_version: 16`, and leave the `agb` v16 profile and its ~17 pins unchanged. — **Reversibility:** costly — profile identity is pinned by evidence manifests and lint.
- Add an explicit project-selected BIOS boot state: `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, `0x03007FFC=0`; apply it once after reset and ROM load and re-apply it after every reset. Label it project-selected BIOS-boot emulation, not BIOS equivalence. — **Reversibility:** one-way — the boot state is a behavioral contract that later phases and evidence depend on.
- `0x03007FFC=0` means "no handler installed" and is a named stop; the trampoline must never jump to `0x0`. — **Reversibility:** costly — it fixes the handler-pointer policy for Phase 51.

#### Decided autonomously
- [Registry] Q: "Where does the `kind` field live?" → Selected: "a per-service `kind` field in the existing `services` array, with a schema bump to /2" — cheap to undo: the registry is a local JSON contract with one parity gate.
- [Runner] Q: "How is the provider list parsed?" → Selected: "a bounded comma-list parser with a fixed maximum length, reusing the existing profile read path" — cheap to undo: internal code.
- [Tests] Q: "What test approach?" → Selected: "extend the existing CMake contract/parity gates and add unit tests in the existing C test binary; no new dependency" — cheap to undo: test-only.

### Claude's Discretion
- Exact refusal-code names, the parser's fixed maximum length, and the JSON shape of the boot-state section, provided they follow the existing naming and refusal conventions.

### Deferred Ideas (OUT OF SCOPE)
- `HALTCNT` as a guest-writable register; nested IRQ support; SVC/System-mode modeling — all deferred to v2 requirements.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-11 | The closed HLE registry gains an explicit `kind` (`swi` \| `irq`) and the named services `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, and `irq`; unknown, empty, duplicate, or misspelled names are refused at profile time; the `agb` v16 profile and its pins remain unchanged. | Sections: Verified Repository Facts, Registry Schema /2, CheckHleServices rewrite, Profile Closure, Pitfalls 1/4/5/6/12. |
| HLE-12 | The runner accepts a bounded comma-separated provider list and maps it to the HLE mask; unknown or malformed tokens refuse the run with a stable result; the mask-0 no-BIOS path stays byte-identical. | Sections: Runner Provider Parser, Mask-0 Byte-Identity Control, Pitfalls 3/7/8/10. |
| HLE-13 | The `agb-hle` profile v2 declares the full provider/service list and an explicit project-selected BIOS boot state (`SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, `0x03007FFC=0`), applied once after reset and ROM load and re-applied after every reset; the state is labeled project-selected, not BIOS equivalence. | Sections: Profile v2 and Boot State, Boot-State Apply Seam, Reset Re-Apply, Validation Architecture. |
</phase_requirements>

## Summary

Phase 50 is a **contract change**, not a behavior feature. The chain that must move together is:

`contracts/hle-services.json` → `cmake/CheckHleServices.cmake` → `cmake/CheckProfile.cmake` profile closure → `runner/run.c` provider→mask mapping → `src/hle_services.h` → `src/cpu.c` dispatch → `profiles/agb-hle.json` + `docs/profile-agb-hle.md` → `contracts/hle-evidence.json` + `tests/gates/test_hle_evidence.py` + inventory.

Every link has a pin, and a partial change fails a different gate. The highest-value planning work is to sequence the registry schema, the per-service C table, the profile v2/doc, and the evidence pins in one wave, then add the runner parser and boot-state seam.

Three findings dominate the plan:

1. **The registry gate is cpuset-only today.** `CheckHleServices.cmake` pins `GBL_PIN_HLE_SERVICES cpuset`, requires `swi == 11`, requires `DF0B`/`EF0B0000`, and requires the two cpuset-specific identity sources for *every* service. Adding five services requires a per-service pin table (name, kind, SWI, encodings, identity sources), not a relaxed gate. `[VERIFIED: cmake/CheckHleServices.cmake:44-49,134,169-216]`

2. **The new mask bits can leak into the CpuSet planner.** `gbl_cpu_dispatch_swi` unconditionally calls `gbl_cpu_hle_plan_cpuset` for any registered, mask-enabled SWI. If the `agb-hle` v2 provider enables `halt`, `intrwait`, `vblankintrwait`, and `cpufastset` before Phases 52-53 implement them, a guest calling those SWIs gets CpuSet count/bit-26/`r3=0x170` semantics. Phase 50 must add a per-service dispatch identity and a named stop for registered-but-unimplemented services (or an equivalent guard), or it introduces the exact CP-1 planner leak the milestone research says to avoid. `[VERIFIED: src/cpu.c:2624-2654,5004-5025]` `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md]`

3. **The boot state is a machine seam with a reset contract.** `gbl_machine_reset` clears `hle_service_mask` and every register bank. The runner installs the mask after ROM identity verification; the adapter (Phase 54) re-applies the mask after reset. The clean design is an explicit `gbl_machine_apply_hle_boot_state` called by the runner immediately after a nonzero mask install, and by the adapter after every reset — *not* a side effect of `gbl_machine_set_hle_services`, which would change the state of every low-level CPU test that sets only the mask. `[VERIFIED: src/machine.c:5772-5780,5908-5914,5957-5966]` `[VERIFIED: runner/run.c:2336-2353]` `[CITED: .planning/research/v15.0-first-visible-session/PITFALLS.md:140-166]`

**Primary recommendation:** Treat Phase 50 as one atomic contract change. In Plan 1, land the registry `/2` schema, the per-service C table and mask constants, and the per-service parity gate. In Plan 2, land the profile v2 + doc + evidence pins. In Plan 3, land the bounded runner parser with a status-returning API and the mask-0 differential control. In Plan 4, land the boot-state constants, apply API, runner call, reset re-apply test, and boot-state/profile parity control. Add the per-service dispatch identity in Plan 1 so the new bits cannot reach the CpuSet planner.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Registry authority and schema | Build-time contract (JSON + CMake gate) | — | The registry is a closed contract; its validity is a build-time gate, not runtime logic. |
| Profile closure and refusal | Build-time profile gate (`CheckProfile.cmake`) | — | Unknown/empty/duplicate/misspelled services must refuse at profile time with stable reasons. |
| Provider → mask mapping | Runner host layer (`runner/run.c`) | Core name→bit table (`src/hle_services.h`) | The runner parses the profile provider; the core owns the closed name/mask table. |
| Mask enforcement and SWI dispatch | Core machine (`src/cpu.c`) | — | Every HLE branch is gated on `machine->hle_service_mask`; mask 0 keeps the no-BIOS path. |
| Boot-state application | Core machine (`src/machine.c`) | Runner (once after load) / adapter (after reset) | The machine owns the constants and the writes; the host owns *when* to apply them. |
| Profile/registry/boot-state parity | Test/gate layer (Python/CMake) | — | Cross-file drift is detected by hermetic gates over tracked text. |
| Evidence pins and inventory | Test/gate layer (`contracts/hle-evidence.json`, `tests/inventory/*.txt`) | — | New checks must be registered, inventoried, and manifested together. |

## Standard Stack

No new runtime or build dependency. The phase uses the existing stack.

### Core
| Library/Tool | Version | Purpose | Why Standard |
|--------------|---------|---------|--------------|
| C17 | project floor | Core, runner, machine | Existing canonical machine and runner. |
| CMake | 3.25 floor (local 4.4.3) | Build and script-mode contract gates | Existing gate style; `cmake_minimum_required(VERSION 3.25)` in the gate scripts. |
| Ninja | local 1.13.2 | Build generator | Existing `ci` preset generator. |
| CTest | CMake 3.25+ | Test registration and lane selection | Existing `tests/*.cmake` registration. |
| Python 3 standard library | 3.8+ (local 3.15.2) | Hermetic parity/evidence gates | Existing `unittest` gates; no new package. |

### Supporting
| Library/Tool | Version | Purpose | When to Use |
|--------------|---------|---------|-------------|
| `string(JSON)` / `cmake/GblJson.cmake` | CMake built-in | Parse registry/profile JSON in gates | All CMake-side validation. |
| `tests/gates/json_mutate.cmake` | in-tree | Mutate copies for negative controls | Every new refusal control. |
| `cmake/ExpectFail.cmake` | in-tree | Assert non-zero exit and stable reason | Every negative control. |
| `gbl_finding` / `gbl_findings_finish` | in-tree | Stable reason codes and `ok (...)` output | Registry/profile validators. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Hand-maintained C table + parity gate | Generate `src/hle_services.h` from JSON at build time | Rejected: the project's review model is the hand-maintained list plus the gate; codegen hides the contract. |
| Existing bounded runner profile scanner | A general C JSON parser | Rejected: adds attack surface and code for one string field. |
| Explicit boot-state apply API | Auto-apply inside `gbl_machine_set_hle_services` | Rejected for Phase 50: it changes the state of every low-level CPU test that sets only the mask; an explicit call keeps mask-0 and unit tests unchanged. |

**Installation:** none.

**Version verification:** local `cmake --version` → 4.4.3; `ninja --version` → 1.13.2; `python3 --version` → 3.15.2; `cc --version` → Apple clang 21.0.0. The project floor is CMake 3.25 and Python 3.8; both are satisfied.

## Package Legitimacy Audit

**Not applicable.** This phase installs no external package. It changes in-tree JSON, CMake, C, Markdown, and test files only. No registry lookup or legitimacy verdict is needed.

## Verified Repository Facts

These are the source-of-truth values the plan must change or preserve. Quotes are verbatim from files read this session.

| Fact | Verified value (verbatim) | Source |
|------|---------------------------|--------|
| Registry schema is `/1` | `"schema": "gamebloke.hle-services/1",` | `contracts/hle-services.json:2` |
| Registry closed set is `cpuset` only | `set(GBL_PIN_HLE_SERVICES cpuset)` | `cmake/CheckHleServices.cmake:44` |
| Registry pins SWI 11 for every service | `if(NOT "${swi}" STREQUAL "11")` | `cmake/CheckHleServices.cmake:176` |
| Registry pins cpuset encodings | `DF0B` / `EF0B0000` checks | `cmake/CheckHleServices.cmake:186-191` |
| Registry requires cpuset identity sources for every service | `set(GBL_PIN_HLE_IDENTITY_SOURCES "GBATEK BIOS Functions" "GBA BIOS Reference, SWI 0x0B CpuSet")` | `cmake/CheckHleServices.cmake:47-49` |
| Registry schema check | `if(NOT "${schema}" STREQUAL "gamebloke.hle-services/1")` | `cmake/CheckHleServices.cmake:134` |
| C table shape | `X(cpuset, 11u, GBL_HLE_SERVICE_CPUSET)` | `src/hle_services.h:13` |
| Mask constants | `#define GBL_HLE_SERVICE_CPUSET UINT32_C(1u << 0)` and `#define GBL_HLE_SERVICE_MASK_ALL GBL_HLE_SERVICE_CPUSET` | `include/gamebloke/gamebloke.h:623-624` |
| Runner mask mapping is exact compare | `if (provider != NULL && strcmp(provider, "hle:cpuset") == 0) { return GBL_HLE_SERVICE_CPUSET; } return 0u;` | `runner/run.c:479-485` |
| Runner installs mask after ROM identity | `gbl_machine_set_hle_services(machine, gbl_runner_hle_mask_from_provider(result->bios_provider))` | `runner/run.c:2336-2353` |
| Reset clears the mask | `machine->hle_service_mask = 0u;` | `src/machine.c:5779` |
| Reset clears all CPU state | `machine->cpu = (gbl_cpu_state){ 0 }; machine->cpu.cpsr = UINT32_C(0x000000DF); machine->cpu.execution_address = UINT32_C(0x08000000);` | `src/machine.c:5843-5845` |
| Reset entry point | `void gbl_machine_reset(gbl_machine *machine) { ... gbl_machine_clear_mutable_state(machine); }` | `src/machine.c:5908-5914` |
| Mask setter rejects unknown bits | `(service_mask & ~GBL_HLE_SERVICE_MASK_ALL) != 0u` | `src/machine.c:5961` |
| SWI dispatch leaks the CpuSet planner | `if (!gbl_cpu_hle_plan_cpuset(machine, unit)) { ... }` for every mask-enabled registered service | `src/cpu.c:2636-2649` |
| HLE executor assumes the CpuSet plan | `static bool gbl_cpu_hle_swi_execute(...)` reads `plan->count`, `plan->unit_width`, `plan->fill` | `src/cpu.c:5004-5025` |
| `agb-hle` is v1, contract v16, cpuset only | `"profile_version": 1, "contract_version": 16, ... "bios_provider": "hle:cpuset", "hle": { "services": ["cpuset"] }` | `profiles/agb-hle.json:3-11` |
| `agb` is v16, provider none | `"profile_version": 16, ... "bios_provider": "none"` | `profiles/agb.json:3-8` |
| Profile doc version lines | `profile_version: 1` / `contract_version: 16` | `docs/profile-agb-hle.md:18-19` |
| Profile doc pinned HLE sentence | `` `hle.services` list names `cpuset` `` | `docs/profile-agb-hle.md:63-66` |
| Profile closure dedupes/sorts sets | `list(REMOVE_DUPLICATES e)`, `list(SORT e)`, `gbl__profile_hle_same_set` | `cmake/CheckProfile.cmake:3437-3451,3522-3528` |
| Profile closure reason | `gbl_finding(profile bad-hle-service ...)` for missing/empty/duplicate/unknown/mismatch | `cmake/CheckProfile.cmake:3458-3529` |
| `-DHLE` is optional | `if(DEFINED HLE AND NOT "${HLE}" STREQUAL "") { include(...CheckHleServices.cmake) ... }` | `cmake/CheckProfile.cmake:3638-3646` |
| Doc HLE sync uses the array order | `set(pinned "`hle.services` list names `${display}`")` | `cmake/CheckProfile.cmake:3238-3243` |
| Evidence manifest pins agb-hle v1/cpuset | `"profile_version": 1, "contract_version": 16, "bios_provider": "hle:cpuset"` | `contracts/hle-evidence.json:13-18` |
| Evidence gate constants | `AGB_HLE_VERSION = 1`, `AGB_HLE_PROVIDER = "hle:cpuset"` | `tests/gates/test_hle_evidence.py:31-35` |
| Runner test asserts cpuset provider | `strcmp(result.bios_provider, "hle:cpuset") == 0` | `tests/runner_test.c:5714` |
| HLE runner gate asserts cpuset provider | `expect_json_field("${HLE_JSON}" "hle:cpuset" claim bios_provider)` | `tests/gates/hle_runner.cmake:80` |
| Relocation gate asserts cpuset provider | `NOT provider STREQUAL "hle:cpuset"` | `tests/gates/runner_relocation.cmake:472` |
| Profile positive expects v1 | `gbl_expect_pass(COMMAND ${cmd} REGEX "profile: ok \\(agb v1,")` | `tests/gates/profile_case.cmake:2297` |
| Registry positive expects 1 entry | `REGEX "hle: ok \\(1 entries\\)"` | `tests/gates/hle_case.cmake:55` |
| Registry `bad_schema` control mutates to `/2` | `gbl_json_mutate_set("${f}" "\"gamebloke.hle-services/2\"" schema)` | `tests/gates/hle_case.cmake:75` |
| Boot state values (requirement) | `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, `0x03007FFC=0` | `.planning/REQUIREMENTS.md:19-23`; `.planning/phases/50-.../50-CONTEXT.md:55-58` |
| Boot state application contract | "Apply it exactly once, after reset and ROM load, when the HLE mask is installed. Do not apply it on a running machine. For the API and Libretro adapter, apply it after every reset." | `.planning/research/v15.0-first-visible-session/PITFALLS.md:155` |
| Reset re-apply contract | "Re-apply the mask and the HLE boot state after every `gbl_machine_reset` (including `retro_reset`)." | `.planning/research/v15.0-first-visible-session/PITFALLS.md:351` |

## Architecture Patterns

### System Architecture Diagram

```
                          contracts/hle-services.json  (schema /2, six services, kind)
                                     |
                     cmake/CheckHleServices.cmake  (per-service pin table)
                                     |
 profile JSON ──> cmake/CheckProfile.cmake ──(-DHLE)──> profile closure (bad-hle-service)
 (bios_provider,        |                                      |
  hle.services,         |                                      v
  bios_boot_state)      |                         closed name set + stable refusals
                        v
              docs/profile-agb-hle.md  <── doc-sync gates (version, contract_version,
                        |                    hle.services sentence, boot-state table)
                        v
              runner/run.c: read top-level bios_provider (bounded scanner)
                        |
                        v
              bounded provider-list parser ──> uint32 mask (or stable refusal)
                        |                              |
                        |                              v
                        |                 src/hle_services.h (name/kind/swi/mask/planner)
                        |                              |
                        v                              v
              gbl_machine_set_hle_services(machine, mask)
                        |
                        v
              gbl_machine_apply_hle_boot_state(machine)   [only when mask != 0]
                        |        SP_usr=0x03007F00, SP_irq=0x03007FA0,
                        |        SP_svc=0x03007FE0, [0x03007FF8]=0, [0x03007FFC]=0
                        v
              run loop: src/cpu.c mask-gated dispatch
                        |
        mask == 0 ──────┴──────> unchanged no-BIOS exception path (byte-identical)
        mask != 0 ─────────────> per-service dispatch (cpuset implemented; others named stop)

 reset path (Phase 54 adapter):
   gbl_machine_reset()  -> clears mask + boot state (all banks zero)
   adapter              -> set mask again + apply boot state again
```

### Recommended Project Structure

No new directories. The touched surface is:

```
contracts/hle-services.json                 # schema /2, six services, per-service kind
contracts/hle-evidence.json                 # agb-hle pin -> v2 + full provider
cmake/CheckHleServices.cmake                # per-service pin table + kind validation
cmake/CheckProfile.cmake                    # boot-state validation + doc sync
profiles/agb-hle.json                       # v2, full list, boot-state section
profiles/agb.json                           # UNCHANGED (v16, SHA pinned)
docs/profile-agb-hle.md                     # v2 narrative, provider list, boot-state section
include/gamebloke/gamebloke.h               # five new mask constants + boot-state constants
src/hle_services.h                          # per-service table with kind/swi/mask/planner
src/cpu.c                                   # per-service dispatch identity; no planner leak
src/machine.c                               # apply boot state; reset remains clearing
runner/run.c / runner/run.h                 # bounded parser + status-returning mask mapping
runner/result.c                             # any new stop-reason token (if added)
tests/gates/test_hle_parity.py              # C table <-> contract <-> profile/boot parity
tests/gates/hle_case.cmake                  # registry negatives + count/schema updates
tests/gates/profile_case.cmake              # v2 positive, doc anchors, boot-state negatives
tests/gates/hle_runner.cmake                # provider claim + parser controls
tests/gates/runner_relocation.cmake         # provider claim
tests/runner_test.c                         # mask mapping + dispatch + provider updates
tests/gates/runner_case.cmake               # boundary provider -> refusal
tests/inventory/ci.txt / hygiene.txt        # any new test ids
tests/gates.cmake / tests/ci_gates.cmake    # registrations
```

### Pattern 1: Per-service closed registry (not a relaxed gate)

**What:** Replace the cpuset-only pins with a table keyed by name. Each row pins `kind`, the SWI number (or none for `irq`), the Thumb/ARM encodings (or none), and the canonical identity sources. The validator reads each service, finds its pinned row, and reports the same stable reason codes (`bad-kind`, `bad-swi`, `bad-encoding`, `bad-identity-*`, `bad-evidence-ceiling`, `unknown-name`, `duplicate-name`).

**When to use:** For every service in `contracts/hle-services.json`. The `irq` row is `kind: "irq"` with no `swi` and no `encodings`; a fake SWI on it must fail.

**Example (shape, not final prose):**
```cmake
# cmake/CheckHleServices.cmake — pinned rows
set(GBL_PIN_HLE_SERVICES
  "cpuset|swi|11|DF0B|EF0B0000"
  "cpufastset|swi|12|DF0C|EF0C0000"
  "halt|swi|2|DF02|EF020000"
  "intrwait|swi|4|DF04|EF040000"
  "vblankintrwait|swi|5|DF05|EF050000"
  "irq|irq|||")
```
Source: existing gate structure at `cmake/CheckHleServices.cmake:44-216`; SWI numbers from the milestone research (`CpuFastSet` 0x0C, `Halt` 0x02, `IntrWait` 0x04, `VBlankIntrWait` 0x05) `[CITED: .planning/research/v15.0-first-visible-session/SUMMARY.md]`.

### Pattern 2: Profile-time closure vs run-time parser

**What:** Keep the two boundaries distinct. `CheckProfile.cmake` closes the profile's `hle.services` and the `bios_provider` names against the registry at *profile time*. The runner's parser validates the same grammar at *run time* and maps names to mask bits. The profile-time closure already reports `bad-hle-service` for missing/empty/duplicate/unknown/mismatch; the runner must report a distinct refusal for a grammar-valid but unknown name (e.g., `unknown-hle-service`) and must not silently map it to 0.

**When to use:** Any `hle:` provider. Keep `none`, `project-stub`, `replacement:*`, and `user-official@*` at mask 0.

**Example:**
```c
/* runner/run.c — status-returning mapping (recommended shape) */
typedef enum gbl_runner_hle_provider_status {
    GBL_RUNNER_HLE_PROVIDER_OK = 0,
    GBL_RUNNER_HLE_PROVIDER_UNKNOWN,
    GBL_RUNNER_HLE_PROVIDER_MALFORMED,
    GBL_RUNNER_HLE_PROVIDER_TOO_MANY
} gbl_runner_hle_provider_status;

gbl_runner_hle_provider_status gbl_runner_hle_mask_from_provider(
    const char *provider, uint32_t *mask_out);
```
The parser splits on `,`, bounds the token count, looks up each token in `GBL_HLE_SERVICE_TABLE`, ORs the bits, and returns `UNKNOWN` on the first miss. The runner maps a non-OK status to `GBL_RUNNER_REFUSED`, `refusal_postcondition = "guest-not-executed"`, `termination = "refused-before-run"`.

### Pattern 3: Explicit boot-state apply seam

**What:** Add a machine API that applies the fixed project-selected constants and refuses on a machine that is not freshly reset/loaded. The runner calls it once after a successful nonzero mask install. The adapter (Phase 54) calls it after every reset, after re-installing the mask.

**When to use:** Only after reset and ROM load, before the first guest instruction. Never mid-run.

**Example:**
```c
/* include/gamebloke/gamebloke.h */
#define GBL_HLE_BOOT_SP_IRQ UINT32_C(0x03007FA0)
#define GBL_HLE_BOOT_SP_SVC UINT32_C(0x03007FE0)
#define GBL_HLE_BOOT_SP_USR UINT32_C(0x03007F00)
#define GBL_HLE_BOOT_FLAG_WORD_ADDRESS UINT32_C(0x03007FF8)
#define GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS UINT32_C(0x03007FFC)

/* src/machine.c */
gbl_time_status gbl_machine_apply_hle_boot_state(gbl_machine *machine)
{
    if (machine == NULL || !machine->initialized ||
        machine->cpu.retired_instructions != 0u ||
        machine->master_cycles != 0u) {
        return GBL_TIME_STATUS_INVALID_ARGUMENT; /* not a fresh reset/load */
    }
    machine->cpu.usr_r8_14[5] = GBL_HLE_BOOT_SP_USR;   /* r13 in User/System */
    machine->cpu.irq_r13_14[0] = GBL_HLE_BOOT_SP_IRQ;  /* r13 in IRQ */
    machine->cpu.svc_r13_14[0] = GBL_HLE_BOOT_SP_SVC;  /* r13 in SVC */
    /* IWRAM is zero after reset; write explicitly to pin the policy. */
    machine->iwram[0x7FF8] = 0u; machine->iwram[0x7FF9] = 0u;
    machine->iwram[0x7FFC] = 0u; machine->iwram[0x7FFD] = 0u;
    machine->iwram[0x7FFE] = 0u; machine->iwram[0x7FFF] = 0u;
    return GBL_TIME_STATUS_OK;
}
```
Source: register-bank layout `[VERIFIED: include/gamebloke/gamebloke.h:708-727]`; reset/clear behavior `[VERIFIED: src/machine.c:5772-5780,5843-5845,5908-5914]`.

### Pattern 4: Per-service dispatch identity (prevent CP-1)

**What:** Give each table row a planner/identity tag. `gbl_cpu_hle_service_mask` returns the bit only for `kind: swi` rows; `gbl_cpu_dispatch_swi` switches on the tag: `cpuset` → the existing CpuSet planner; `none`/unimplemented → `GBL_CPU_UNIT_HLE_STOP` with a new named reason (e.g., `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED`). Phase 52 replaces the tag with the real per-service planner.

**When to use:** In Phase 50, before the profile enables the new mask bits. Without this, `Halt`/`IntrWait`/`CpuFastSet` calls run CpuSet semantics.

**Example:**
```c
/* src/hle_services.h */
#define GBL_HLE_SERVICE_TABLE(X) \
    X(cpuset,         swi, 11u, GBL_HLE_SERVICE_CPUSET,         cpuset) \
    X(cpufastset,     swi, 12u, GBL_HLE_SERVICE_CPUFASTSET,     none)   \
    X(halt,           swi,  2u, GBL_HLE_SERVICE_HALT,           none)   \
    X(intrwait,       swi,  4u, GBL_HLE_SERVICE_INTRWAIT,       none)   \
    X(vblankintrwait, swi,  5u, GBL_HLE_SERVICE_VBLANKINTRWAIT, none)   \
    X(irq,            irq,  0u, GBL_HLE_SERVICE_IRQ,            none)
```
The parity gate parses the tag and pins `cpuset` → `cpuset`; Phase 52 changes `none` to real planners. The `irq` row is skipped by the SWI lookup because `kind != swi`.

### Anti-Patterns to Avoid

- **Fake SWI for the IRQ trampoline.** It is `kind: "irq"`, no SWI. A fake SWI becomes a published contract.
- **Relaxing the closed set.** Do not turn `unknown-name` into a warning or accept arbitrary names to make the new services pass.
- **One planner for all services.** Do not leave the unconditional `gbl_cpu_hle_plan_cpuset` call.
- **Applying boot state inside the mask setter.** It changes every low-level CPU test that sets only the mask; keep the apply call explicit.
- **Applying boot state mid-run.** Guard on `retired_instructions == 0 && master_cycles == 0`.
- **Hardcoding `hle:cpuset` in many places.** Use the table and the profile's provider string; update the pins once.
- **Skipping the evidence manifest/inventory.** New non-control tests are invisible unless registered, sorted, and manifested.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON parsing in CMake | A custom parser | `string(JSON)` / `cmake/GblJson.cmake` | Existing loader handles escapes, duplicate keys, depth, UTF-8, trailing garbage. |
| Provider grammar | A new grammar | `gbl_bios_provider_valid` (CMake) + the runner's mirror | They are already kept byte-for-byte aligned (255-byte bound, comma list). |
| Service name → mask bit | A second lookup table | `GBL_HLE_SERVICE_TABLE` invoked with a name-lookup macro | One hand-maintained table; the parity gate covers it. |
| Negative controls | Ad-hoc shell mutations | `tests/gates/json_mutate.cmake` + `cmake/ExpectFail.cmake` | They assert the mutation changed something and the stable reason appears. |
| Profile/doc sync | A new doc parser | `gbl__profile_doc_*_sync` helpers | They already normalize whitespace, fenced blocks, comments, and tables. |
| Evidence reconciliation | Manual check lists | `tests/gates/test_hle_evidence.py` | It reconciles the manifest with the inventory in both directions. |
| Mask-0 proof | A new golden binary | Existing determinism/runner controls + a differential `none` vs no-profile run | The mask-0 branch is structurally untouched; the differential proves equal output. |

**Key insight:** Every piece of this seam already has a gate. The phase's risk is *pin drift*, not missing machinery. Extending the existing gates is cheaper and safer than adding parallel ones.

## Runtime State Inventory

This is a schema/profile migration plus a runtime boot-state addition, so the runtime categories are answered explicitly.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | None. The registry, profiles, docs, and evidence manifest are tracked text; no database or datastore stores the service names. | None. |
| Live service config | None. There is no external service configuration carrying the service names. | None. |
| OS-registered state | None. No scheduler, launchd, pm2, or systemd registration references the HLE names. | None. |
| Secrets/env vars | None. The boot-state values are public constants, not secrets. The `profile_path` is caller-supplied and already bounded. | None. |
| Build artifacts | The build tree (`build/ci`) caches the old registry/profile/header; reconfigure after the change. The generated fixture index and any sandbox copies are rebuilt. | Reconfigure `cmake --preset ci`; no migration. |
| Machine runtime state | `machine->hle_service_mask` and the boot state are cleared by `gbl_machine_reset`. The adapter must re-install the mask and re-apply the boot state after every reset. | Code + test; Phase 54 wires the adapter. |

## Common Pitfalls

### Pitfall 1: The new mask bits reach the CpuSet planner (CP-1)
**What goes wrong:** The `agb-hle` v2 provider enables `halt`, `intrwait`, `vblankintrwait`, and `cpufastset`; `gbl_cpu_dispatch_swi` finds a nonzero bit and unconditionally calls `gbl_cpu_hle_plan_cpuset`. A guest `Halt` runs CpuSet count/bit-26/`r3=0x170` semantics.
**Why it happens:** The current dispatch has one hardcoded planner and the table only has one service.
**How to avoid:** Add a per-service dispatch tag (Pattern 4) and a named stop for registered-but-unimplemented services. Phase 52 replaces the tag with real planners.
**Warning signs:** A `Halt`/`IntrWait`/`CpuFastSet` SWI produces a CpuSet-shaped register effect or guard stop.

### Pitfall 2: Boot state applied on a running machine or clobbering a guest stack
**What goes wrong:** Applying `SP_usr=0x03007F00` after the guest has set its own stack overwrites guest state.
**Why it happens:** The apply call is placed after the run loop starts, or a reset re-apply is attempted without a reset.
**How to avoid:** Guard on `retired_instructions == 0 && master_cycles == 0`; call once after load and once after each reset.
**Warning signs:** A guest that sets `SP` early behaves differently; a mid-run apply changes the trace.

### Pitfall 3: Reset clears the mask and boot state, and nothing re-applies them
**What goes wrong:** `gbl_machine_reset` zeroes `hle_service_mask` and all banks. After `retro_reset`, HLE is off and `SP_irq=0`.
**Why it happens:** The adapter (Phase 54) forgets the re-install.
**How to avoid:** Document and test the reset sequence: `reset` → `set mask` → `apply boot state`. Phase 50 proves the machine sequence; Phase 54 wires the adapter.
**Warning signs:** A reset-then-run test falls back to `no-bios-*`; the trampoline push faults after reset.

### Pitfall 4: The registry gate still pins cpuset-only
**What goes wrong:** Adding services fails `bad-swi`, `bad-encoding`, `bad-identity-sources`, or `unknown-name` because the gate still requires `swi == 11`, `DF0B`/`EF0B0000`, and the cpuset sources for every entry.
**Why it happens:** The gate is a closed cpuset pin, not a generic schema validator.
**How to avoid:** Replace the single pin with a per-service pin table (Pattern 1).
**Warning signs:** `hle.lint` fails on the new entries with a cpuset-specific reason.

### Pitfall 5: Pin drift across profile, doc, evidence manifest, and tests
**What goes wrong:** The profile is v2 but `contracts/hle-evidence.json` still says v1/`hle:cpuset`; `test_hle_evidence.py` fails, or the runner tests assert the old provider.
**Why it happens:** The `agb-hle` identity is pinned in at least six places.
**How to avoid:** Update in one wave: `profiles/agb-hle.json`, `docs/profile-agb-hle.md`, `contracts/hle-evidence.json`, `tests/gates/test_hle_evidence.py`, `tests/gates/hle_runner.cmake`, `tests/gates/runner_relocation.cmake`, `tests/runner_test.c`, `tests/gates/profile_case.cmake`.
**Warning signs:** `gates.hle.evidence.unit` reports `agb_hle_profile: profile_version is 1`, or `hle.runner.cpuset` reports a provider mismatch.

### Pitfall 6: The schema bump breaks the existing negative control
**What goes wrong:** `hle.nc.bad_schema` mutates the schema to `/2`, which is now valid, so the control passes when it should fail.
**Why it happens:** The control's mutation was written for `/1`.
**How to avoid:** Change the control to mutate to `/1` (or `/3`), and update the `copy` positive from `1 entries` to `6 entries`.
**Warning signs:** `hle.nc.bad_schema` no longer fails.

### Pitfall 7: The mask-0 path is changed by the parser
**What goes wrong:** An early `hle:` branch or a new refusal changes `none`/`project-stub`/empty/NULL behavior.
**Why it happens:** The parser is inserted before the existing zero-return logic.
**How to avoid:** Keep `none`, `project-stub`, `replacement:*`, `user-official@*`, empty, and NULL returning mask 0 and no refusal. Add a differential control: the same fixture under no profile and under `bios_provider: none` yields identical status/reason/cycles/instructions/trace.
**Warning signs:** `runner.nc.*` or `hle.runner.cpuset` control 1 changes.

### Pitfall 8: Duplicate provider tokens diverge between profile-time and run-time
**What goes wrong:** The grammar allows `hle:cpuset,cpuset`, the closure dedupes it (`list(REMOVE_DUPLICATES)`), but the runner refuses it. A profile passes lint and fails at run.
**Why it happens:** The closure compares sets; the runner is a list parser.
**How to avoid:** Decide one policy. Recommended: accept duplicate tokens idempotently (OR the same bit), matching the existing grammar and closure. If refusing, tighten the grammar/closure too.
**Warning signs:** A profile passes `profile.lint.agb-hle` but the runner refuses.

### Pitfall 9: `hle:unknown` behavior change breaks existing tests
**What goes wrong:** The old behavior maps `hle:unknown` to mask 0 (`no-bios-swi`); HLE-12 requires an unknown token to refuse the run.
**Why it happens:** The old exact compare returned 0 for every non-cpuset token.
**How to avoid:** Update the low-level mask-mapping test (`tests/runner_test.c:5622-5634`), the dispatch table (`tests/runner_test.c:260-261`), and the boundary-provider positive (`tests/gates/runner_case.cmake:575-599`) intentionally. Add a runner-level refusal control.
**Warning signs:** `runner.unit` or `runner.case.profile_valid` fails on `hle:unknown`/the 255-byte boundary.

### Pitfall 10: New tests are not registered, inventoried, or manifested
**What goes wrong:** A new `gbl_add_test` is not in `tests/inventory/ci.txt` (sorted), or a new non-control HLE test is not in `contracts/hle-evidence.json`, so `InventoryCompare` or `gates.hle.evidence.unit` fails.
**Why it happens:** The inventory and manifest are separate gates.
**How to avoid:** Add the row to `tests/inventory/ci.txt` in sorted order; add any non-control HLE check to `contracts/hle-evidence.json`. Prefer extending existing test IDs to avoid new rows.
**Warning signs:** `inventory: configure-mismatch` or `manifest: ci HLE check missing from manifest`.

### Pitfall 11: `contract_version` is accidentally bumped to 2
**What goes wrong:** The policy validators use `contract_version` first (`gbl__profile_policy_version`). Setting it to 2 fails the CPU (≥5), IRQ (≥7), PPU (≥15), and audio (≥16) minimums.
**Why it happens:** The `profile_version` bump is confused with the contract version.
**How to avoid:** Keep `contract_version: 16`; change only `profile_version` to 2.
**Warning signs:** `profile.lint.agb-hle` reports `cpu-policy-value: profile_version: expected 5 or later`.

### Pitfall 12: The doc-sync anchors are stale
**What goes wrong:** `gbl__profile_doc_hle_sync` expects the pinned sentence with the profile's exact service set; the old doc sentence names only `cpuset`.
**Why it happens:** The narrative is a second source that must be updated with the array.
**How to avoid:** Update `docs/profile-agb-hle.md` to list all six names in the profile's array order, and update the `profile_case.cmake` mutation anchors.
**Warning signs:** `profile: doc-hle-mismatch`.

### Pitfall 13: `0x03007FFC=0` is treated as a valid handler
**What goes wrong:** The trampoline jumps to `0x0` or treats zero as an address.
**Why it happens:** The boot state sets the pointer to zero but the policy is not recorded.
**How to avoid:** Record `zero-means-no-handler-installed` as a named stop in the profile/registry; Phase 51 enforces it.
**Warning signs:** A zero handler pointer produces a bus error at `0x0` rather than a named HLE stop.

### Pitfall 14: The boot state overlaps the guest mailbox
**What goes wrong:** The boot state writes IWRAM `0x03007FF8`/`0x03007FFC`, and a test assumes the mailbox at `0x03007FC0` is untouched.
**Why it happens:** Both are in IWRAM.
**How to avoid:** The addresses do not overlap (mailbox is 20 bytes at `0x03007FC0`–`0x03007FD3`; the boot state writes `0x03007FF8`–`0x03007FFF`). Assert the mailbox bytes are unchanged in the boot-state test.
**Warning signs:** A mailbox case id changes after applying the boot state.

## Code Examples

### Registry schema /2 (shape)
```json
{
  "schema": "gamebloke.hle-services/2",
  "services": [
    {
      "name": "cpuset",
      "kind": "swi",
      "swi": 11,
      "encodings": { "thumb": "DF0B", "arm": "EF0B0000" },
      "identity_basis": "secondary-source-qualified",
      "identity_sources": ["GBATEK BIOS Functions", "GBA BIOS Reference, SWI 0x0B CpuSet"],
      "parameters": { "...": "..." },
      "guard": "...",
      "return": "...",
      "evidence_ceiling": "secondary-source-qualified identity; specification-based semantics; no Nintendo BIOS equivalence"
    },
    {
      "name": "irq",
      "kind": "irq",
      "identity_basis": "secondary-source-qualified",
      "identity_sources": ["GBATEK GBA Interrupt Control", "GBA BIOS Reference, IRQ Dispatcher"],
      "handler_pointer": "0x03007FFC",
      "zero_handler_policy": "no-handler-installed-named-stop; never jump to 0x0",
      "return": "...",
      "evidence_ceiling": "project-selected trampoline contract; secondary-source-qualified dispatcher identity; no Nintendo BIOS equivalence"
    }
  ]
}
```
Source: existing schema/entry shape `[VERIFIED: contracts/hle-services.json:1-26]`; kind decision `[VERIFIED: .planning/phases/50-.../50-CONTEXT.md:24-40]`.

### Mask constants
```c
/* include/gamebloke/gamebloke.h */
#define GBL_HLE_SERVICE_CPUSET         UINT32_C(1u << 0)
#define GBL_HLE_SERVICE_CPUFASTSET     UINT32_C(1u << 1)
#define GBL_HLE_SERVICE_HALT           UINT32_C(1u << 2)
#define GBL_HLE_SERVICE_INTRWAIT       UINT32_C(1u << 3)
#define GBL_HLE_SERVICE_VBLANKINTRWAIT UINT32_C(1u << 4)
#define GBL_HLE_SERVICE_IRQ            UINT32_C(1u << 5)
#define GBL_HLE_SERVICE_MASK_ALL \
    (GBL_HLE_SERVICE_CPUSET | GBL_HLE_SERVICE_CPUFASTSET | \
     GBL_HLE_SERVICE_HALT | GBL_HLE_SERVICE_INTRWAIT | \
     GBL_HLE_SERVICE_VBLANKINTRWAIT | GBL_HLE_SERVICE_IRQ)
```
Source: existing bit-0 constant and `MASK_ALL` `[VERIFIED: include/gamebloke/gamebloke.h:623-624]`; bit order `[VERIFIED: .planning/phases/50-.../50-CONTEXT.md:37-40]`.

### Profile v2 (shape)
```json
{
  "schema": "gamebloke.profile/1",
  "profile_version": 2,
  "contract_version": 16,
  "id": "agb",
  "machine": "agb",
  "boot": "direct-start",
  "bios_provider": "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq",
  "hle": {
    "services": ["cpuset", "cpufastset", "halt", "intrwait", "vblankintrwait", "irq"]
  },
  "bios_boot_state": {
    "classification": "project-selected",
    "hardware_qualification": "UNKNOWN",
    "equivalence": "not-nintendo-bios-equivalent",
    "sp_irq": "0x03007FA0",
    "sp_svc": "0x03007FE0",
    "sp_usr": "0x03007F00",
    "flag_word_address": "0x03007FF8",
    "flag_word_value": 0,
    "handler_pointer_address": "0x03007FFC",
    "handler_pointer_value": 0,
    "zero_handler_policy": "no-handler-installed-named-stop; never jump to 0x0",
    "apply": "once-after-reset-and-rom-load",
    "reapply": "after-every-reset"
  }
}
```
Source: existing profile head `[VERIFIED: profiles/agb-hle.json:1-11]`; boot-state values `[VERIFIED: .planning/REQUIREMENTS.md:19-23]`; `contract_version: 16` decision `[VERIFIED: .planning/phases/50-.../50-CONTEXT.md:51-54]`.

### Boot-state test shape
```c
/* tests/cpu_test.c (new selector) */
gbl_machine machine = { 0 };
gbl_machine_init(&machine, &allocator);
gbl_load_rom(&machine, image, sizeof image);
gbl_machine_set_hle_services(&machine, GBL_HLE_SERVICE_MASK_ALL);
test_case(gbl_machine_apply_hle_boot_state(&machine) == GBL_TIME_STATUS_OK);
test_case(machine.cpu.usr_r8_14[5] == UINT32_C(0x03007F00));
test_case(machine.cpu.irq_r13_14[0] == UINT32_C(0x03007FA0));
test_case(machine.cpu.svc_r13_14[0] == UINT32_C(0x03007FE0));
/* flag word and handler pointer are zero; mailbox bytes unchanged */
test_case(gbl_machine_peek(&machine, UINT32_C(0x03007FF8), &v, 2u) == GBL_PEEK_STATUS_OK && v == 0u);
/* reset clears; re-apply restores */
gbl_machine_reset(&machine);
test_case(machine.cpu.irq_r13_14[0] == 0u);
gbl_machine_set_hle_services(&machine, GBL_HLE_SERVICE_MASK_ALL);
test_case(gbl_machine_apply_hle_boot_state(&machine) == GBL_TIME_STATUS_OK);
test_case(machine.cpu.irq_r13_14[0] == UINT32_C(0x03007FA0));
```
Source: reset behavior `[VERIFIED: src/machine.c:5772-5780,5843-5845,5908-5914]`; bank layout `[VERIFIED: include/gamebloke/gamebloke.h:708-727]`.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `gamebloke.hle-services/1`, `cpuset` only | `gamebloke.hle-services/2` with per-service `kind` and six services | Phase 50 | Registry, gate, C table, profile, and evidence all move together. |
| Exact `strcmp(provider, "hle:cpuset")` | Bounded comma-list parser mapped to the mask | Phase 50 | Unknown/malformed tokens refuse; `none`/`project-stub` stay mask 0. |
| `agb-hle` v1, `hle:cpuset` | `agb-hle` v2, full list, project-selected boot state | Phase 50 | The profile declares the seam later phases use; `agb` v16 stays byte-identical. |
| No IRQ boot state (`SP_irq=0`) | Explicit `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, zero flag/handler | Phase 50 | Phase 51 can push the frame; the trampoline must never jump to `0x0`. |

**Deprecated/outdated:**
- The cpuset-only pin in `CheckHleServices.cmake` and the exact `hle:cpuset` compare in the runner are superseded, not deprecated as APIs; the mask-0 behavior is preserved.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | New service SWI numbers are `cpufastset=0x0C`, `halt=0x02`, `intrwait=0x04`, `vblankintrwait=0x05`. | Registry /2 | Wrong number → registry, gate, and dispatch wrong. Source: milestone research (`[CITED: SUMMARY.md]`), not re-fetched from GBATEK this session. |
| A2 | New service encodings follow the cpuset scheme: Thumb `DFnn`, ARM `EFnn0000`. | Registry /2 | Wrong encoding → parity gate pins the wrong bytes. Verify against the ARM SWI encoding before pinning. |
| A3 | Identity sources for the new services are the GBATEK BIOS Functions/Halt/Interrupt pages plus the GBA BIOS Reference SWI/dispatcher pages. | Registry /2 | The gate would pin the wrong source strings. Confirm exact citation labels. |
| A4 | An explicit `gbl_machine_apply_hle_boot_state` is better than auto-applying in the mask setter. | Boot state | Auto-apply would change low-level CPU tests and couple boot state to "any nonzero mask". |
| A5 | Duplicate provider tokens should be accepted idempotently, matching the grammar and closure. | Runner parser | If refused, a profile that passes lint can fail at run. |
| A6 | The boot-state JSON shape and doc-sync format are a planning choice. | Profile v2 | A different shape is fine if the gate pins it and the doc matches. |
| A7 | A new named stop (`hle-service-not-implemented`) is the honest way to keep registered-but-unimplemented services from running CpuSet semantics. | Dispatch identity | Reusing `unsupported-hle-swi` conflates unregistered and unimplemented. |
| A8 | New tests can be minimized by extending existing IDs; otherwise they must be added to the inventory and evidence manifest. | Validation | A missing inventory/manifest row fails the gates. |
| A9 | Applying the boot state in the runner changes `SP` for `agb-hle` runs, but the owned synthetic ROMs do not use the stack. | Boot state | If a test ROM uses `SP`, its behavior changes; verify each `agb-hle` runner fixture. |
| A10 | `contract_version` stays 16 while `profile_version` becomes 2. | Profile v2 | Changing `contract_version` fails the CPU/IRQ/PPU/audio minimums. |
| A11 | The historical Phase 48 replay record keeps `bios_provider: hle:cpuset` and is not rewritten. | Evidence pins | Rewriting it would falsify the historical replay. |
| A12 | The boot state is project-selected, not a BIOS-equivalence claim. | Boot state | Any wording that implies equivalence violates the evidence ceiling. |

## Open Questions

1. **Per-service dispatch identity in Phase 50 vs Phase 52.**
   - What we know: `gbl_cpu_dispatch_swi` unconditionally calls the CpuSet planner; the milestone research says Phase 50 must avoid CP-1; HLE-20 (per-service planners) is Phase 52.
   - What's unclear: whether Phase 50 should add a table `planner` tag with a named stop, or a smaller `service == 11` guard.
   - Recommendation: table tag + named stop (`hle-service-not-implemented`). It scales into Phase 52 and keeps the registry/table parity honest.

2. **Boot-state API and reset re-apply.**
   - What we know: `gbl_machine_reset` clears the mask and all banks; HLE-23 says the adapter re-applies the mask and boot state.
   - What's unclear: whether Phase 50 should also make reset re-apply automatically.
   - Recommendation: explicit apply API; Phase 50 tests the reset → set mask → apply sequence; Phase 54 wires the adapter. Do not change reset semantics.

3. **Duplicate provider tokens.**
   - What we know: the grammar allows duplicates; the closure dedupes; the current runner returns 0 for `hle:cpuset,cpuset`.
   - What's unclear: whether HLE-12's "malformed" includes duplicates.
   - Recommendation: accept duplicates idempotently (OR the bit), matching the grammar/closure; document it in the parser test.

4. **Boot-state JSON shape and doc sync.**
   - What we know: the shape is Claude's discretion; the profile gate and doc sync must pin it.
   - What's unclear: whether to add a new doc-sync helper or a pinned sentence.
   - Recommendation: a `bios_boot_state` object with the values above and a `## BIOS boot state` table; extend the doc-sync helpers to require it when the profile declares it.

5. **New stop reason name and result token.**
   - What we know: `runner/run.c` maps `GBL_CPU_STOP_*` to strings.
   - What's unclear: whether the new stop belongs in `cpu_policy`'s `cpu_stop` table.
   - Recommendation: name it `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED` → `hle-service-not-implemented`; it is an HLE stop, not a CPU-policy stop, so it does not belong in the six-row `cpu_stop` table.

6. **Exact new-service identity sources and encodings.**
   - What we know: the cpuset pattern and the SWI numbers.
   - What's unclear: the canonical source labels the gate should pin.
   - Recommendation: pin the GBATEK and GBA BIOS Reference labels used by the existing cpuset entry, with the service-specific page names; verify the encoding strings before pinning.

7. **New test IDs vs extending existing IDs.**
   - What we know: `tests/inventory/ci.txt` and `contracts/hle-evidence.json` must move together.
   - What's unclear: how many new controls to add.
   - Recommendation: extend `test_hle_parity.py`, `hle_case.cmake`, `profile_case.cmake`, and `hle_runner.cmake`; add new control IDs only for genuinely new reason codes, and update the inventory + manifest in the same plan.

8. **Mask-0 byte-identity proof.**
   - What we know: the mask-0 branch must stay untouched; there is no pre-change golden binary in the tree.
   - What's unclear: whether a differential `none` vs no-profile run is sufficient.
   - Recommendation: keep the mask-0 code path structurally unchanged; add a differential control (same fixture, `none` vs no profile) asserting identical status/reason/cycles/instructions/trace, plus the existing `agb` SHA pin and determinism gates.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CMake | Build, script gates | ✓ | 4.4.3 | Project floor 3.25; no fallback needed. |
| Ninja | Build generator | ✓ | 1.13.2 | CMake's default generator. |
| Python 3 | Parity/evidence gates | ✓ | 3.15.2 | Project floor 3.8; no fallback needed. |
| C compiler | Core/runner/tests | ✓ | Apple clang 21.0.0 | Pinned CI compiler; the `build.nc.compiler_id_guard` test must stay live. |
| `build/ci` tree | Canonical local workflow | ✗ (not configured) | — | Run `cmake --preset ci`; no source change needed. |
| ARM toolchain | Diagnostics lanes only | Not required this phase | — | Phase 50 does not change diagnostics. |
| Docker | Optional pinned lanes | Not required this phase | — | Use the local `ci` preset. |

**Missing dependencies with no fallback:** none.

**Missing dependencies with fallback:** the `build/ci` tree is absent; configure it with `cmake --preset ci` before running focused selectors.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | CTest (CMake 3.25+) with CMake script-mode gates, Python `unittest`, and the in-tree C `check.h` harness |
| Config file | `CMakePresets.json` (`ci` configure/build/test/workflow presets); `tests/*.cmake` registrations |
| Quick run command | `cmake --preset ci && ctest --preset ci -L hle --output-on-failure` (or `ctest --test-dir build/ci -L hle --output-on-failure`) |
| Full suite command | `cmake --workflow --preset ci` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| HLE-11 | Registry schema /2, `kind` per service, six-name closed set, unknown/empty/duplicate/misspelled refused | CMake gate + negative controls | `ctest --test-dir build/ci -R '^hle\.(lint|nc\.|pos\.)' --output-on-failure` | ✅ extend `cmake/CheckHleServices.cmake`, `tests/gates/hle_case.cmake` |
| HLE-11 | C table ↔ contract parity, per-service kind/SWI/mask, `MASK_ALL` | Python unittest | `ctest --test-dir build/ci -R '^gates\.hle\.parity\.unit$' --output-on-failure` | ✅ extend `tests/gates/test_hle_parity.py` |
| HLE-11 | Profile closure refuses missing/empty/duplicate/unknown/mismatch; `agb` v16 unchanged | CMake gate + negative controls | `ctest --test-dir build/ci -R '^profile\.(lint|nc\.bad_hle_service|pos\.agb_hle)$' --output-on-failure` | ✅ extend `cmake/CheckProfile.cmake`, `tests/gates/profile_case.cmake` |
| HLE-12 | Bounded provider list → mask; unknown/malformed refuse; mask-0 identical | C unit + runner integration + differential control | `ctest --test-dir build/ci -R '^(runner\.unit|hle\.runner\.cpuset|hle\.determinism)$' --output-on-failure` | ✅ extend `tests/runner_test.c`, `tests/gates/hle_runner.cmake`; add a differential control |
| HLE-13 | `agb-hle` v2 full list + boot state; applied once after reset+load; re-applied after reset; project-selected | CMake profile gate + C unit + parity gate | `ctest --test-dir build/ci -R '^(profile\.lint\.agb-hle|profile\.pos\.agb_hle|cpu\.boot_state|gates\.hle\.parity\.unit)$' --output-on-failure` | ✅ extend `profiles/agb-hle.json`, `docs/profile-agb-hle.md`, `cmake/CheckProfile.cmake`; add the C selector |
| HLE-13 / SC4 | `agb` v16 SHA unchanged; evidence manifest/inventory reconciled | Python unittest | `ctest --test-dir build/ci -R '^(gates\.phase49\.evidence\.unit|gates\.hle\.evidence\.unit)$' --output-on-failure` | ✅ extend `contracts/hle-evidence.json`, `tests/gates/test_hle_evidence.py` |

### Sampling Rate
- **Per task commit:** the focused selector for the changed gate (e.g., `-R '^hle\.'` or `-R '^profile\.'`).
- **Per wave merge:** `cmake --workflow --preset ci` (full lane) or at minimum `ctest --preset ci --output-on-failure`.
- **Phase gate:** full `cmake --workflow --preset ci` green, including `gates.hle.parity.unit`, `gates.hle.evidence.unit`, `gates.phase49.evidence.unit`, `profile.lint`, `profile.lint.agb-hle`, `hle.lint`, `hle.runner.cpuset`, and the new controls.

### Wave 0 Gaps
- [ ] `cmake/CheckHleServices.cmake` — per-service pin table (kind/SWI/encodings/sources) and `bad-kind` reason.
- [ ] `tests/gates/hle_case.cmake` — update `copy` count to 6, `bad_schema` to `/1`, add `bad_kind`, `irq_with_swi`, `swi_missing_swi` controls.
- [ ] `tests/gates/test_hle_parity.py` — parse kind/SWI/mask/planner, pin per-service mask bits, extend negative controls, add profile/boot-state parity.
- [ ] `tests/gates/profile_case.cmake` — v1→v2 positive regex, doc sentence anchors, boot-state value/doc controls.
- [ ] `tests/runner_test.c` — status-returning mask mapping, unknown/duplicate/boundary cases, provider assertion.
- [ ] `tests/gates/hle_runner.cmake` and `tests/gates/runner_relocation.cmake` — provider claim update.
- [ ] `tests/gates/runner_case.cmake` — 255-byte boundary provider becomes a run refusal (or a grammar-only check).
- [ ] `tests/cpu_test.c` — `boot_state` selector (apply, guard, reset, re-apply, mailbox unchanged).
- [ ] `contracts/hle-evidence.json` and `tests/gates/test_hle_evidence.py` — agb-hle v2 + full provider; keep the agb SHA pin.
- [ ] `tests/inventory/ci.txt` / `hygiene.txt` — add any new test IDs in sorted order.
- [ ] `tests/gates.cmake` / `tests/ci_gates.cmake` — register any new controls/selectors.

## Security Domain

`security_enforcement` is enabled (`true`) and `security_asvs_level` is `1` in `.planning/config.json`. This phase is input-validation-heavy and has no authentication, session, access-control, or cryptography surface.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No auth surface. |
| V3 Session Management | no | No session surface. |
| V4 Access Control | no | No access-control surface. |
| V5 Input Validation | yes | Strict JSON/provider grammar, bounded reads, closed registry set, duplicate/NUL/non-UTF-8/trailing-garbage refusal, bounded token count, stable refusal codes. |
| V6 Cryptography | no | No cryptography; SHA-256 is used only as an identity digest by existing gates. |

### Known Threat Patterns for this stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Malicious profile/provider enables an unintended service | Tampering | Closed registry set + exact name match + mask bits; unknown names refuse. |
| Unbounded provider list / long token DoS | Denial of Service | 255-byte stored-provider bound + fixed maximum token count; no dynamic allocation. |
| Duplicate JSON keys / nested `bios_provider` smuggling | Tampering | Existing depth-aware scanner refuses duplicate keys and ignores nested keys. |
| NUL / non-UTF-8 / trailing garbage in the profile | Tampering | Existing reader refuses all three; keep the parser after the reader. |
| Path traversal via `--profile` | Tampering | Caller-supplied path is already bounded and read once; no change. |
| Integer overflow in mask math | Tampering | Six bits in a `uint32_t`; `MASK_ALL` bounds the setter; no arithmetic on attacker values. |
| Zero handler pointer treated as an address | Elevation of Privilege / Tampering | Record `0x03007FFC=0` as a named stop; never jump to `0x0` (Phase 51 enforces). |
| BIOS-equivalence overclaim in the registry/doc | Repudiation | `bad-evidence-ceiling` rejects a primary-source or equivalence claim; label project-selected. |

## Sources

### Primary (HIGH confidence)
- Repository files read directly this session:
  `contracts/hle-services.json`, `cmake/CheckHleServices.cmake`, `cmake/CheckProfile.cmake`,
  `cmake/CheckContract.cmake`, `profiles/agb-hle.json`, `profiles/agb.json`,
  `src/hle_services.h`, `src/cpu.c`, `src/machine.c`,
  `include/gamebloke/gamebloke.h`, `runner/run.c`, `runner/run.h`,
  `contracts/hle-evidence.json`, `docs/profile-agb-hle.md`,
  `tests/gates/test_hle_parity.py`, `tests/gates/test_hle_evidence.py`,
  `tests/gates/hle_case.cmake`, `tests/gates/profile_case.cmake`,
  `tests/gates/hle_runner.cmake`, `tests/gates/runner_relocation.cmake`,
  `tests/gates/runner_case.cmake`, `tests/gates/hle_determinism.cmake`,
  `tests/runner_test.c`, `tests/cpu_test.c`, `tests/gates.cmake`,
  `tests/ci_gates.cmake`, `tests/core.cmake`, `tests/inventory/ci.txt`,
  `tests/inventory/hygiene.txt`, `CMakePresets.json`, `.planning/config.json`,
  `.planning/REQUIREMENTS.md`, `.planning/phases/50-contract-registry-profile-and-hle-boot-state/50-CONTEXT.md`,
  `docs/jsmolka-source-audit.md`, `docs/evidence-contract.md`, `AGENTS.md`.
- `.planning/research/v15.0-first-visible-session/SUMMARY.md` (approved milestone research; authoritative design).
- `.planning/research/v15.0-first-visible-session/PITFALLS.md` (CP-1 planner leak, CP-4 boot state, reset re-apply).
- `.planning/research/v15.0-first-visible-session/FEATURES.md` (service semantics and IWRAM map).

### Secondary (MEDIUM confidence)
- GBATEK — BIOS Functions, BIOS Halt Functions, GBA Interrupt Control, BIOS RAM Usage:
  <https://problemkaputt.de/gbatek.htm> (referenced through the milestone research; not re-fetched this session).
- GBA BIOS Reference — IRQ Dispatcher/Boot/IWRAM, SWI 0x02, 0x04, 0x05, 0x0B, 0x0C:
  <https://retrointernals.github.io/gba-bios-reference/> (referenced through the milestone research).
- ARM7TDMI Technical Reference Manual DDI 0210C — exception entry/return and SWI encoding
  (referenced through the milestone research; the exact new encoding strings are `[ASSUMED]` until pinned).

### Tertiary (LOW confidence)
- None used for implementation. The milestone research's comparison-only mGBA/VBA-M/emibios notes are not implementation sources.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependency; the toolchain and gates were read directly.
- Architecture: HIGH for the existing seam and the pins; MEDIUM for the explicit boot-state API and the per-service dispatch tag (design recommendations).
- Pitfalls: HIGH — every pitfall is grounded in a read code path or a named project gate; the mitigations are MEDIUM where they are design choices.

**Research date:** 2026-12-09
**Valid until:** 30 days for the stable repo facts; 7 days for the new-service encodings/identity-source strings and the boot-state design, which should be confirmed during planning.
