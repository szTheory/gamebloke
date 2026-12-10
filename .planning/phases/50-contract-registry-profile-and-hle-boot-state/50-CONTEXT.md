# Phase 50: Contract, Registry, Profile, and HLE Boot State - Context

**Gathered:** 2026-12-09
**Status:** Ready for planning

<domain>
## Phase Boundary

This phase builds the shared contract seam for the whole milestone and changes no
runtime behavior. It extends the closed HLE registry with an explicit `kind`
(`swi` | `irq`) and the new services, replaces the runner's exact
`hle:cpuset` comparison with a bounded provider-list parser, bumps the
`agb-hle` profile to v2 with the project-selected BIOS boot state, and keeps the
`agb` v16 profile, its pins, and the mask-0 no-BIOS path byte-identical. It does
not implement the IRQ trampoline, the wait services, or `CpuFastSet` behavior;
those are Phases 51-53.

</domain>

<decisions>
## Implementation Decisions

### Registry schema and service set
- Bump `contracts/hle-services.json` to schema `gamebloke.hle-services/2` with an
  explicit per-service `kind` (`swi` | `irq`). The closed set is `cpuset`
  (`swi: 11`, existing `DF0B` / `EF0B0000`), `cpufastset`, `halt`, `intrwait`,
  `vblankintrwait`, and `irq` (`kind: "irq"`, no SWI number). — **Reversibility:**
  costly — the schema is pinned by `cmake/CheckHleServices.cmake`, the profile
  closure, and the registry-to-contract parity gate; changing it later needs
  coordinated updates to all three.
- Do not invent a fake SWI number for the IRQ trampoline; it is `kind: "irq"`. —
  **Reversibility:** one-way — a fake SWI would become a published contract that
  later services could depend on.
- Unknown, empty, duplicate, or misspelled service names are refused at profile
  time with a stable reason. — **Reversibility:** reversible — validation logic
  only.
- Append mask bits after the existing `cpuset` bit 0 in this order:
  `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, `irq`; update `MASK_ALL`
  and the per-service pins. — **Reversibility:** costly — the mask is part of the
  result contract and the runner/provider mapping.

### Runner provider list and mask
- Replace the exact `hle:cpuset` string compare in
  `gbl_runner_hle_mask_from_provider` with a bounded comma-separated provider
  list parser; unknown or malformed tokens refuse the run with a stable result. —
  **Reversibility:** costly — the runner result contract is observed by consumers.
- The mask-0 no-BIOS path must stay byte-identical. — **Reversibility:**
  reversible — enforced by a negative-control test.

### Profile v2 and boot state
- Bump `profiles/agb-hle.json` to `profile_version: 2`, keep
  `contract_version: 16`, and leave the `agb` v16 profile and its ~17 pins
  unchanged. — **Reversibility:** costly — profile identity is pinned by evidence
  manifests and lint.
- Add an explicit project-selected BIOS boot state: `SP_irq=0x03007FA0`,
  `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, `0x03007FFC=0`;
  apply it once after reset and ROM load and re-apply it after every reset. Label
  it project-selected BIOS-boot emulation, not BIOS equivalence. —
  **Reversibility:** one-way — the boot state is a behavioral contract that later
  phases and evidence depend on.
- `0x03007FFC=0` means "no handler installed" and is a named stop; the trampoline
  must never jump to `0x0`. — **Reversibility:** costly — it fixes the
  handler-pointer policy for Phase 51.

### Decided autonomously
- [Registry] Q: "Where does the `kind` field live?" → Selected: "a per-service `kind` field in the existing `services` array, with a schema bump to /2" — cheap to undo: the registry is a local JSON contract with one parity gate.
- [Runner] Q: "How is the provider list parsed?" → Selected: "a bounded comma-list parser with a fixed maximum length, reusing the existing profile read path" — cheap to undo: internal code.
- [Tests] Q: "What test approach?" → Selected: "extend the existing CMake contract/parity gates and add unit tests in the existing C test binary; no new dependency" — cheap to undo: test-only.

### Claude's Discretion
- Exact refusal-code names, the parser's fixed maximum length, and the JSON shape
  of the boot-state section, provided they follow the existing naming and refusal
  conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `contracts/hle-services.json` (currently schema `gamebloke.hle-services/1`) and
  the `cmake/CheckHleServices.cmake` parity gate.
- `profiles/agb-hle.json` (currently `profile_version: 1`,
  `contract_version: 16`, `bios_provider: "hle:cpuset"`) and
  `docs/profile-agb-hle.md`.
- `src/hle_services.h`, the decode-time HLE dispatch in `src/cpu.c`, and
  `gbl_runner_hle_mask_from_provider` in the runner.
- `cmake/CheckProfile.cmake` and the existing profile lint lanes.

### Established Patterns
- Plan at decode, execute at commit; every new branch is gated on the HLE mask so
  mask 0 stays byte-identical.
- Closed registries are validated at profile time and refuse with stable reasons.
- Workstream planning files are symlinked from `.planning/` into
  `.planning/workstreams/bios-less-service-path/`.

### Integration Points
- Registry → `CheckHleServices.cmake` → profile closure (`CheckProfile.cmake`) →
  runner mask → `src/cpu.c` dispatch.
- The Libretro adapter will consume the mask and boot state in Phase 54; this
  phase does not touch the adapter.

</code_context>

<specifics>
## Specific Ideas

- The approved research SUMMARY
  (`.planning/research/v15.0-first-visible-session/SUMMARY.md`) is the
  authoritative design source. Its "Recommended trampoline contract" and
  "Corollary conflict: IntrWait and CPSR.I" sections govern Phases 51-52.
- The boot state is project-selected BIOS-boot emulation, never BIOS equivalence.

</specifics>

<deferred>
## Deferred Ideas

- `HALTCNT` as a guest-writable register; nested IRQ support; SVC/System-mode
  modeling — all deferred to v2 requirements.

</deferred>
