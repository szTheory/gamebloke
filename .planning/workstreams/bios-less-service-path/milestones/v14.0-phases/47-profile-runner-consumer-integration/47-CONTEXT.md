# Phase 47: Profile/Runner/Consumer Integration - Context

**Gathered:** 2026-12-09
**Status:** Ready for planning

<domain>
## Phase Boundary

Prove the Phase 46 HLE path end-to-end through the real runner with an owned
synthetic HLE-SWI ROM under `agb-hle`, and prove the profile and its result claim
survive package install and relocation. All public CI content is owned synthetic;
no Nintendo BIOS bytes, no BIOS file, no private content. The `agb` v16 profile,
its pins, and its evidence remain unchanged. No Golden Sun replay (Phase 48) and
no evidence-ceiling docs close-out (Phase 49).

</domain>

<decisions>
## Implementation Decisions

### Owned synthetic HLE-SWI ROM
- Add a generated `owned-hle-cpuset.gba` fixture (like `owned-arm-swi.gba`) that
  executes `hle:cpuset` copy and fill through the real runner under `agb-hle` and
  records its verdict in the IWRAM mailbox. Generated at test time; digest
  recorded; no checked-in binary required.
- The ROM exercises dispatch (Thumb and/or ARM) and the CpuSet memory effects;
  the test asserts `status`, `reason`, `claim.bios_provider == "hle:cpuset"`, the
  mailbox verdict, and the copied/filled memory. Controls: the same ROM under
  `agb` (no HLE) stops at `no-bios-swi`; an unsupported SWI under `agb-hle`
  stops `unsupported-hle-swi`.

### Evidence manifest
- New `contracts/hle-evidence.json` (schema `gamebloke.hle-evidence/1`) lists the
  HLE check IDs public CI must run. A gate compares the manifest against the CI
  inventory so a dropped HLE check fails. Service semantics stay in
  `contracts/hle-services.json`; CI bookkeeping stays separate.
  — **Reversibility:** costly — a public contract read by the evidence/inventory
  gate and later close-out.

### Installed-consumer / relocation
- Install `profiles/agb-hle.json` into the package under
  `share/gamebloke/profiles/` and extend the existing `runner.relocation` gate to
  run the relocated installed runner with `--profile <relocated>/share/...`.
  The gate proves the profile ships, the relocated runner reads it, and
  `claim.bios_provider` is still `hle:cpuset` with the semantic CpuSet effects.
  — **Reversibility:** costly — packaging contents are a published install
  contract.

### Decided autonomously
- [ROM] Q: "How is the HLE-SWI ROM produced?" → Selected: "generated `owned-hle-cpuset.gba`, digest recorded" — test-only fixture.
- [Checks] Q: "What does the ROM assert?" → Selected: "dispatch + CpuSet memory effects + mailbox verdict, with no-HLE and unsupported controls" — test-only.
- [Lanes] Q: "Where do the new gates run?" → Selected: "ci + hygiene (hygiene for manifest/inventory comparison), exact inventory rows" — inventory edits.

### Claude's Discretion
- The ROM's instruction layout, mailbox case IDs, the gate names, and the exact
  JSON keys in `contracts/hle-evidence.json` beyond the required check-id list.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/determinism_test.c:1634` — `gbl_interleave_fixture` generates
  `owned-arm-swi.gba`; the same generator shape produces the HLE ROM.
- `tests/runner_test.c:5650` — owned-fixture path and runner profile cases.
- `tests/gates/runner_relocation.cmake` — installs `bin/gamebloke-run` to a
  prefix, renames it, and runs from an unrelated cwd; extend it for the profile.
- `tests/core.cmake:86-108` — `runner.relocation`, `_admitted`, `_control`
  registrations.
- `runner/run.c:479-485` — exact `hle:cpuset` → mask mapping; `--profile` reader
  from Phase 45; `claim.bios_provider` emission.
- `contracts/hle-services.json` — service authority.
- `tests/inventory/{ci,hygiene}.txt` — exact test rows.

### Established Patterns
- Owned fixtures are generated at test time from C test code, with digests.
- Installed-consumer gates install to a prefix, relocate it, and run from an
  unrelated cwd.
- Manifests are tracked JSON authorities checked by a gate against the tree.

### Integration Points
- `CMakeLists.txt` install rules (profile asset).
- `tests/gates/runner_relocation.cmake` / `tests/core.cmake`.
- `tests/runner_test.c` or a new gate for the HLE runner case.
- `contracts/hle-evidence.json` + a comparison gate.
- `tests/inventory/*.txt`.

</code_context>

<specifics>
## Specific Ideas

- Public CI must run the dispatch and CpuSet checks using only owned synthetic
  content; the HLE ROM is generated, not downloaded.
- The result must report the HLE provider with the semantic CpuSet memory
  effects observed, not merely a successful status.
- `agb` v16 pins and evidence remain unchanged; assert `profiles/agb.json` is
  byte-identical.

</specifics>

<deferred>
## Deferred Ideas

- Golden Sun route replay under `agb-hle` — Phase 48 (local/private).
- Evidence-ceiling docs, CI timeout recalibration, audit — Phase 49.
- Other BIOS services — v2 requirements.
- BIOS file execution, save access, real-time, presentation, license/release —
  out of scope owner gates.

</deferred>
