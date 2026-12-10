# Milestones

## v14.0 BIOS-Less Service Path (Shipped: 2026-12-09)

**Phases completed:** 5 phases, 15 plans, 23 tasks

**Key accomplishments:**
- G4 S1 authorization and the SWI 0x0B CpuSet identity are now tracked, machine-checked records, committed in an order that proves no implementation preceded the decision.
- A closed `cpuset` HLE registry, an opt-in `agb-hle` profile (lineage v1 / contract v16), its full synchronized narrative, and a `contract_version` fallback that keeps `agb` v16 green.
- A dedicated HLE registry validator plus the `bad-hle-service` profile closure, so an unknown, misspelled, duplicate, or empty service name is refused at profile time while `gbl_bios_provider_valid` stays grammar-only.
- `--profile PATH` with a bounded top-level scanner and a profile-driven `claim.bios_provider`, plus a REFUSED matrix (`bad-bios-provider`, `profile-missing`, `profile-unreadable`) while the no-flag `none` claim stays byte-identical.
- Decode-time HLE dispatch for `cpuset`: Thumb DF0B and ARM EF0B0000 run a sequential 16-bit copy without SVC entry or vector 8, and an unregistered SWI stops as `unsupported-hle-swi`.
- The `hle:cpuset` handler now copies and fills 16/32-bit units under the full control word, guards the BIOS region before any write, applies the documented register/mode effects, and charges a fixed project-selected cycle policy exactly once — while mask 0 keeps the no-BIOS path byte-identical.
- The runner now maps the exact `hle:cpuset` profile token to the core HLE mask, installs it after machine/ROM verification, and names `unsupported-hle-swi` / `hle-cpuset-guard` in the result contract — while unknown providers keep the byte-identical no-BIOS path.
- Added the registry-to-contract parity gate (ci+hygiene) and the fresh-process HLE determinism gate (ci+asan), registered their exact lane inventories, and replaced the two stale "HLE not implemented" claims with the shipped Phase 46 ceiling.
- One local/private `agb-hle` replay advanced past the Phase 44 Thumb SWI 0x0B stop to `no-bios-irq` at 198,573 cycles, preserved in a sanitized tracked record and a hermetic ci gate that refuses digests, private paths and overclaims.

---
