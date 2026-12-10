# Phase 46: HLE Dispatch and CpuSet - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-09
**Phase:** 46-hle-dispatch-and-cpuset
**Areas discussed:** HLE core seam, stop vocabulary, CpuSet register effects, cycle/registry/test details

---

## HLE core seam

| Option | Description | Selected |
|--------|-------------|----------|
| Setter seam | Additive `gbl_machine_set_hle_services` (mirrors the power-state seam); core stays profile-agnostic; one binary runs both profiles. | ✓ |
| Add machine field | Changes the public struct size; breaks external callers. | |
| Compile-time define | No runtime profile choice; no-BIOS and HLE cannot coexist. | |

**User's choice:** Setter seam.
**Notes:** Runner maps the active profile's `bios_provider` to the mask.

---

## Stop vocabulary

| Option | Description | Selected |
|--------|-------------|----------|
| Two new named stops | `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` and `GBL_CPU_STOP_HLE_CPUSET_GUARD`; no-BIOS keeps `SWI_NO_BIOS`. | ✓ |
| Reuse `SWI_NO_BIOS` | No enum change, but causes become indistinguishable. | |

**User's choice:** Two new named stops.

---

## CpuSet register/mode effects

| Option | Description | Selected |
|--------|-------------|----------|
| Hardware-audited effects | r3 = `0x170`, r2/flags preserved, r0/r1 advanced on 32-bit copy only; labelled secondary-source-qualified. | ✓ |
| Specification-minimal | Memory effects only; all registers untouched. | |

**User's choice:** Hardware-audited effects.

---

## Decided autonomously

- Cycle policy: project-selected deterministic fixed overhead + per-unit cost,
  documented and labelled project-selected.
- Core registry table: hand-maintained C table + CMake parity gate against
  `contracts/hle-services.json`.
- Runner mapping: only registered `hle:` names enable services; `none`/other
  forms leave HLE off.
- Tests: `tests/gates` + `tests/runner_test.c` in-process controls in the
  correct lane inventories.

## Claude's Discretion

Exact cycle constants within the documented policy, internal handler signature,
and the C table layout.

## Deferred Ideas

Other BIOS services (v2), Phase 47 runner/ROM integration, Phase 48 Golden Sun
replay, and the out-of-scope owner gates.
