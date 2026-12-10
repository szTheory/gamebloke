# Phase 46: HLE Dispatch and CpuSet - Context

**Gathered:** 2026-12-09
**Status:** Ready for planning

<domain>
## Phase Boundary

Implement the opt-in HLE dispatch path in the core: ARM and Thumb SWI
instructions reach a registered service by service number with the correct
return PC/ISA; `hle:cpuset` performs specification-based copy/fill with the
guard and register/mode behavior; execution does not fetch a BIOS vector, enter
SVC mode, or alter the SVC bank/SPSR; and the no-BIOS control still stops at the
same PC and cycle. No profile-file reading in the core, no other BIOS services,
no BIOS bytes. Phase 47 integrates the runner and owned synthetic ROM.

</domain>

<decisions>
## Implementation Decisions

### HLE core seam
- The core learns HLE is active through a new additive public seam,
  `gbl_machine_set_hle_services(gbl_machine *machine, uint32_t service_mask)`,
  mirroring the existing `gbl_machine_set_power_state` seam. The runner maps the
  active profile's `bios_provider` to the mask; the canonical machine stays
  profile-agnostic. — **Reversibility:** costly — it is a public API addition
  consumed by the runner and later phases.
- The mask has one bit per registered service; only `cpuset` is defined. An
  unknown mask bit is refused (no silent enable). Clearing the mask restores the
  exact no-BIOS path.

### Stop vocabulary
- Add two named terminal stops:
  `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` (HLE is on but the SWI service is not
  registered) and `GBL_CPU_STOP_HLE_CPUSET_GUARD` (the CpuSet source range lies
  in the BIOS/unused region). The no-BIOS path keeps `GBL_CPU_STOP_SWI_NO_BIOS`
  at the same PC and cycle. — **Reversibility:** costly — additive public enum
  values that tests and the result contract will pin.
- A condition-false ARM SWI remains a no-op; Thumb SWI has no condition field.

### CpuSet semantics
- Implement the hardware-audited secondary-source register effects: r3 =
  `0x170`, r2 and caller flags preserved, r0/r1 advanced on a 32-bit copy and
  unchanged on a 16-bit copy. Label these `secondary-source-qualified`
  (GBATEK + GBA BIOS Reference hardware audit), not hardware-qualified.
  — **Reversibility:** costly — guest-visible register contract.
- Control word: bits 0–20 count in units, bit 24 fixed-source fill, bit 26
  32-bit (0 = 16-bit). Count 0 is a no-op. Odd counts are legal. Ignored control
  bits are ignored. The guard checks both source start and source end below
  `0x02000000` and writes nothing on violation. Overlap behavior follows
  sequential unit order (the specification's defined behavior for the supported
  subset).
- HLE execution does not fetch a BIOS vector, does not enter SVC mode, and does
  not alter the SVC bank or SPSR. It charges a documented cycle policy.

### Decided autonomously
- [Cycles] Q: "What cycle policy does HLE charge?" → Selected: "Project-selected deterministic policy: fixed dispatch overhead + per-unit cost, documented and labelled project-selected, not hardware timing" — a documented constant table; cheap to retune.
- [Registry] Q: "How does the core hold the service table?" → Selected: "Hand-maintained C table in the core plus a CMake parity gate comparing names/SWI numbers to contracts/hle-services.json" — internal representation; the contract stays the authority.
- [Runner] Q: "How does the runner map the profile to HLE?" → Selected: "Only registered `hle:` names enable their services; none/other forms leave HLE off; unknown names already refused by profile lint" — one mapping function.
- [Tests] Q: "Where does the CpuSet matrix live?" → Selected: "tests/gates + tests/runner_test.c in-process controls in the correct lane inventories" — test-only.

### Claude's Discretion
- Exact cycle constants within the documented project-selected policy, the
  internal handler signature, and the C table's layout, provided the semantics,
  stop names, and determinism above hold.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/cpu.c:599-603` — SWI exception entry selects SVC/vector 8 and
  `GBL_CPU_STOP_SWI_NO_BIOS`; the HLE path must intercept before this.
- `src/cpu.c:2500-2505` — Thumb `DF00` schedules `GBL_EXCEPTION_SWI`.
- `src/cpu.c:3200-3210` — ARM `0F` schedules SWI after the condition check;
  ARM `SWI #0x0B` is `EF0B0000`, not `EF0B` (upper 8 bits only).
- `include/gamebloke/gamebloke.h:598-616` — stop-reason enum (additive values).
- `include/gamebloke/gamebloke.h:840-892` — `gbl_machine` struct; the seam is a
  function, not a new struct field.
- `include/gamebloke/gamebloke.h:1001` — `gbl_machine_init`; `:1008` — the
  power-state seam to mirror.
- `include/gamebloke/gamebloke.h:1112` — `gbl_bus_write` for unit writes.
- `include/gamebloke/gamebloke.h:1070` — `gbl_mailbox_read` (IWRAM mailbox).
- `runner/run.c:2232` — runner machine creation; `runner/run.c` profile reader
  from Phase 45 supplies `bios_provider`.
- `contracts/hle-services.json` — `cpuset`, SWI 11, `DF0B`/`EF0B0000`,
  secondary-source identity.

### Established Patterns
- The core is deterministic and profile-agnostic; the runner adapts profiles.
- Every stop reason is a named enum value; tests assert PC and cycle.
- Project-selected behavior is documented and labelled, never presented as
  hardware-qualified.

### Integration Points
- `src/cpu.c` decode/execute and exception entry.
- `src/machine.c` / `src/bus.c` for the seam and unit writes.
- `include/gamebloke/gamebloke.h` (seam + enum).
- `runner/run.c` (profile → mask).
- `tests/runner_test.c`, `tests/gates/` and lane inventories.

</code_context>

<specifics>
## Specific Ideas

- `CpuSet`: R0 = source, R1 = destination, R2 = control. Guard: abort if source
  start or source end < `0x02000000`; no writes on refusal.
- Thumb encoding `DF0B`; ARM `SWI #0x0B0000` (`EF0B0000`). ARM `SWI #0x0B` is
  not the same service and must not dispatch to `cpuset`.
- Determinism: two fresh processes produce identical trace, cycles, and mailbox.
- Evidence ceiling: deterministic behavior for owned synthetic ROMs; no BIOS
  equivalence, accuracy, compatibility, or playability claim.

</specifics>

<deferred>
## Deferred Ideas

- Other BIOS services (`CpuFastSet`, LZ77, `VBlankIntrWait`/`IntrWait`, Halt,
  Div/Sqrt, affine, IRQ vector) — v2 requirements.
- Runner/owned-ROM integration and installed-consumer gate — Phase 47.
- Golden Sun replay — Phase 48.
- BIOS file execution, save access, real-time, presentation, license/release —
  out of scope owner gates.

</deferred>
