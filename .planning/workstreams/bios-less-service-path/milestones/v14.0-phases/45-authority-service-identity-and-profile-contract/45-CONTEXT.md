# Phase 45: Authority, Service Identity, and Profile Contract - Context

**Gathered:** 2026-12-08
**Status:** Ready for planning

<domain>
## Phase Boundary

Record the owner's G4 authorization (S1, decided 2026-12-08) as a tracked
blocking-human decision record; record the SWI 0x0B identity to its
secondary-source basis; add the opt-in `agb-hle` profile with a closed,
specification-based HLE service registry; make `bios_provider` profile-driven in
the runner and result contract; and add profile/contract refusal controls. No
HLE dispatch or `cpuset` execution code — that is Phase 46. The existing `agb`
v16 profile, its pins, and its no-BIOS evidence remain unchanged.

</domain>

<decisions>
## Implementation Decisions

### Closed registry and profile contract
- The closed HLE service registry lives in a separate authority file,
  `contracts/hle-services.json` (schema `gamebloke.hle-services/1`). It names
  each service, its SWI comment number, accepted ISA encodings, identity basis,
  parameter semantics, and the evidence ceiling. `cpuset` is the only entry.
  — **Reversibility:** costly — it becomes the public contract Phases 46–47 and
  the runner read; changing its shape later means coordinated validator, docs,
  and gate changes.
- `profiles/agb-hle.json` declares `"bios_provider": "hle:cpuset"` and
  `"hle": {"services": ["cpuset"]}`. The profile's service list must exactly
  match the `hle:` names in `bios_provider`: non-empty, duplicate-free, and
  every name present in `contracts/hle-services.json`. An unknown, misspelled,
  duplicate, or empty name is refused at the profile/contract check with the new
  finding `bad-hle-service`; grammar failures keep the existing
  `bad-bios-provider`.
- `profiles/agb-hle.json` starts at `profile_version: 1` as a new profile
  lineage with `id`/`machine` `agb`, `boot` `direct-start`, and `cart.kind`
  `rom-only`. It clones the `agb` v16 policy sections required by the validator
  (timing, bus, ppu, audio, irq/input/power, unmodeled, etc.) without changing
  the `agb` profile, its pins, or its evidence. — **Reversibility:** costly —
  the version is a published profile contract consumed by docs and gates.
- Because the validator's policy-contract minimums (CPU ≥5, IRQ ≥7, PPU ≥15,
  audio ≥16) would reject `profile_version: 1`, the profile also carries
  `contract_version: 16` — the shared policy contract its cloned sections
  implement. The four minimum checks read `contract_version` with a fallback to
  `profile_version`, so `agb` v16 behavior is unchanged. `profile_version`
  remains the lineage's own revision. — **Reversibility:** costly — the field is
  part of the published profile contract and both profile docs.
- Add `docs/profile-agb-hle.md` as the narrative document for the new profile so
  the existing `CheckProfile.cmake` doc-sync validation applies. Update
  `docs/evidence-contract.md` and the `gbl_bios_provider_valid` comment to state
  that `hle:` names are now checked against `contracts/hle-services.json`
  (the grammar itself is unchanged).

### Runner and result contract
- The runner gains an optional `--profile PATH` option. With no flag, behavior
  is unchanged: the claim emits `"bios_provider":"none"`, so existing pins and
  results stay byte-identical. With a profile, a small in-tree reader extracts
  and validates `bios_provider`; no general JSON parser is added.
  — **Reversibility:** costly — `--profile` is a public CLI contract used by
  tests and Phase 47's installed-consumer/relocation gate.
- Every grammar-valid provider form passes through verbatim to
  `claim.bios_provider` (`none`, `project-stub`, `hle:<names>`,
  `replacement:<name>@<commit>`, `user-official@<sha256>`). `machine` and `boot`
  remain fixed `agb` / `direct-start`; Phase 45 does not make them
  profile-driven.
- An unknown or malformed provider produces the existing `REFUSED` state with
  `refusal.code: "bad-bios-provider"` and postcondition `guest-not-executed`.
  No new result state or vocabulary entry. — **Reversibility:** costly — result
  contract consumers and gates pin the refusal shape.
- A missing or unreadable `--profile` file refuses with distinct codes:
  `profile-missing` and `profile-unreadable`, same `REFUSED` state and
  `guest-not-executed` postcondition. Specific codes match the repo's existing
  refusal style (`rom-empty`, `rom-too-short`) and aid diagnosis.

### Decision and identity records
- The G4 decision record is `phases/45-.../45-G4-DECISION.md`, with frontmatter
  mirroring `44-G4-OPTIONS.md`: `gate: G4`, `gate_class: blocking-human`,
  `decision: S1`, `status: authorized`, `decided_by: owner`, `decided_at:
  2026-12-08`. It records that no implementation started before the decision.
- The SWI 0x0B identity record is a separate `45-SWI-0B-IDENTITY.md`: Thumb
  `DF0B` and ARM `SWI #0x0B0000` (`EF0B0000`) both resolve to `CpuSet`; ARM
  `SWI #0x0B` is explicitly not the same service. The identity is labelled
  `secondary-source-qualified` (GBATEK and the GBA BIOS Reference); the primary
  AGB System Call Reference remains unlocated. No primary-source claim.
- Commit the decision record before any implementation commit, so the
  "no implementation before the decision" criterion is provable in history.

### Decided autonomously
- [Records] Q: "Where does the G4 decision record live?" → Selected: "Phase artifact `45-G4-DECISION.md` with 44-G4-OPTIONS-style frontmatter" — a planning file that can be moved or rewritten cheaply.
- [Records] Q: "Where does the SWI 0x0B identity record live?" → Selected: "Separate `45-SWI-0B-IDENTITY.md`" — planning artifact only.
- [Docs] Q: "Narrative doc for the new profile?" → Selected: "`docs/profile-agb-hle.md` mirroring `docs/profile-agb.md`" — doc-only and locally editable.
- [Result] Q: "Which provider forms pass through?" → Selected: "Every grammar-valid form verbatim after validation" — one emission function; cheap to narrow.
- [Result] Q: "Do machine/boot become profile-driven?" → Selected: "No, bios_provider only" — same.
- [Gate] Q: "How is blocking-human preserved after authorization?" → Selected: "`gate_class: blocking-human` plus `status: authorized`" — metadata field.

### Claude's Discretion
- Exact JSON key names inside `contracts/hle-services.json` beyond the required
  name/SWI/identity-basis fields, the internal reader structure, and the names of
  new CMake gate cases, as long as the documented contracts and refusal codes
  above hold.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `cmake/CheckContract.cmake:106-131` — `gbl_bios_provider_valid` is the one
  grammar function used by both the profile and result validators.
- `cmake/CheckProfile.cmake` — profile validator with per-reason-code findings
  and profile/document synchronization; new findings follow its
  `profile: <code>: <detail>` convention.
- `tests/gates/profile_case.cmake` and `tests/gates.cmake:243-275` — the
  pattern for a real-profile lint plus one negative control per reason code.
- `tests/gates/contract_case.cmake` — vocabulary/contract mutation pattern.
- `profiles/agb.json` and `docs/profile-agb.md` — the source shape to clone for
  the new profile and its narrative.
- `runner/main.c` — `parse_options`/`print_usage` are where `--profile` joins.
- `runner/result.c:1854` — the hardcoded claim emission to replace.
- `runner/run.c:216-228` — `gbl_runner_set_refusal` and the existing refusal
  code style (`rom-empty`, `fixture-unknown`, …).

### Established Patterns
- Profiles are JSON authorities; docs are synchronized narratives checked by
  `CheckProfile.cmake`; every gate has a positive and a negative control.
- Result claims use the R1 provider grammar; the runner reports `REFUSED` with
  a stable code and `guest-not-executed` postcondition for pre-execution
  refusals.
- No JSON parser exists in the C sources; the runner must stay dependency-free.

### Integration Points
- `runner/run.h` options struct and `runner/main.c` CLI parsing.
- `runner/result.c` claim writer.
- `cmake/CheckProfile.cmake`, `cmake/CheckContract.cmake`, `cmake/CheckResult.cmake`.
- `tests/gates.cmake` and `tests/runner_test.c` (existing hardcoded-claim
  assertions must keep passing).
- `docs/evidence-contract.md`, `docs/profile-agb.md`.

</code_context>

<specifics>
## Specific Ideas

- G4 owner choice recorded this session: **S1 — author original,
  specification-based HLE for the named `cpuset` subset and the `agb-hle`
  profile**, with no Nintendo BIOS bytes, no BIOS file, and no private content
  in public CI.
- Phase 44 evidence: first confirmed stop is Thumb SWI `0x0B` at PC
  `0x08006864` after 265 instructions / 34,935 cycles; the ARM encoding is
  `SWI #0x0B0000`, not `SWI #0x0B`.
- Rights: write original code from specifications; do not copy HLE from mGBA,
  VBA-M, emibios, or retail-BIOS disassembly; do not use the owner BIOS as a
  source of disassembly or bytes.

</specifics>

<deferred>
## Deferred Ideas

- HLE dispatch and `cpuset` execution semantics — Phase 46.
- Owned synthetic HLE-SWI ROM and installed-consumer/relocation gate — Phase 47.
- Golden Sun replay under `agb-hle` — Phase 48.
- All other BIOS services (`CpuFastSet`, LZ77, `VBlankIntrWait`/`IntrWait`,
  Halt, Div/Sqrt, affine, IRQ vector) — v2 requirements, not this milestone.
- BIOS file execution, save access, real-time, presentation, license/release —
  out of scope owner gates.

</deferred>
