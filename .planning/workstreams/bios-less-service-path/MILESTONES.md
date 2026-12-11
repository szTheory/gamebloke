# Milestones

## v15.0 First Visible Session (Shipped: 2026-12-10)

**Phases completed:** 6 phases, 30 plans, 61 tasks
**Closeout:** override_closeout — known verification overrides: 5 newly acknowledged, 2 carried forward

### Known Gaps

- **HLE-25** (Phase 54, `human_needed`): the owner-run RetroArch session on a
  permitted host has not run. `54-OWNER-SESSION.md` remains `blocking-human`;
  presentation and playability are not claimed. Deferred by owner decision and
  carried into the next milestone's scope discussion.

**Key accomplishments:**
- Closed HLE registry v2 with per-service kind, a cpufastset tracer, and a named hle-service-not-implemented stop that keeps CpuSet semantics off unimplemented services
- Six-service closed HLE registry with explicit kind, irq kept out of the SWI lookup, and a parity gate that pins kind, planner, and per-service mask bits
- Bounded HLE provider-list parser with pre-run refusal of unknown or malformed tokens, idempotent duplicate handling, and a byte-identical mask-0 differential
- agb-hle v2 declaring the six-service provider and a project-selected BIOS boot state, with every evidence pin reconciled and agb v16 untouched
- Project-selected BIOS boot state pinned field by field in the profile gate, mirrored by an exact `## BIOS boot state` doc table, with a negative control that proves each planted mutation fails
- Explicit project-selected BIOS boot state applied once after a nonzero mask install, proven across apply, guard, reset/re-apply, mailbox, and C-to-profile parity
- Asynchronous HLE IRQ trampoline: the 24-byte BIOS frame is pushed to the IRQ stack, the guest ARM handler runs, and BX LR returns through the 0x03007FF4 sentinel to the interrupted instruction without retiring a trampoline unit.
- A hostile IRQ handler word now resolves to a validated ARM address or a distinct named terminal stop before any fetch or write, and a re-entrant entry is refused with hle-irq-nested while the trampoline frame and banks stay intact.
- All four documented IRQ handler return forms resume at the interrupted instruction, and a traced no-op round trip proves the trampoline leaves IF, the flag word, IME, IE, and the handler pointer untouched while trace and instruction counts stay stable and mask 0 matches the IRQ-bit-clear stop record-for-record.
- The closed registry now tags `irq` as the `irq` planner, a wrong-tag control fails any drift back to `none`, and the contract and profile narrative describe the implemented trampoline — frame, sentinel, four return forms, pointer classes, nested refusal, and the four must-nots — inside the unchanged evidence ceiling.
- Halt SWI 0x02 now dispatches through a per-service planner tag that maps to the existing HALTED power state and its (IE & IF) wake path, while the CpuSet planner and executor stay byte-identical behind a new dispatcher.
- IntrWait and VBlankIntrWait now preserve CPSR.I, force IME=1 through a data slot, and wait on the guest-owned 16-bit flag word at 0x03007FF8 while the IRQ trampoline runs the guest handler, completing only when the handler writes the flag word and timing out otherwise.
- The two wait fields now feed the canonical CPU equality, direct-start predicate, digest, and mutation control, and the parity gate pins the halt/intrwait/vblankintrwait planner tags with three wrong-tag drift controls while the CpuSet suites stay byte-identical.
- The closed contract now records Halt, IntrWait, and VBlankIntrWait as implemented wait services with their CPSR.I/IE/IME/flag-word/bounded-timeout semantics, and the `agb-hle` narrative names them implemented with `cpufastset` as the sole remaining registered-but-unimplemented service, while every evidence-ceiling and non-claim stays unchanged.
- CpuFastSet SWI 0x0C runs through its own 32-bit rounded decode, wrapped-span guard, and `hle-cpufastset-guard` stop, with `CpuSet` byte-identical behind the dispatcher.
- CpuFastSet's rounded copy/fill, overshoot, bit-26 indifference, and CpuSet isolation are proven in 41 assertions, and the contract and docs now describe exactly that implemented service.
- An owned synthetic CpuFastSet ROM proves SWI 0x0C copy/fill through the real control runner under `agb-hle` with a `no-bios-swi` mask-0 control, and both check ids are reconciled in public CI.
- The relocated runner re-runs the owned CpuFastSet ROM under the installed `agb-hle` profile, reporting the full provider and case 4802, with a mask-0 control that stops `no-bios-swi`.
- Additive `capture_epoch` publish counter on the PPU, wired through equality and both state digests and proven sensitive by a preview mutation and reset/frame-end assertions
- Runtime `gamebloke_hle` core option that installs the HLE mask after load, re-applies it after reset, and reports per-run capture freshness, with the default `none` delivery path untouched
- Owned input fixtures plus a real-frontend HLE consumer and a differential gate that proves option install/reset, mask-0 refusal, v0 fallback, stale frames, boot SP, and a guest-visible input response
- A gated `gamebloke.phase54-owner-session/1` record template, a hermetic overclaim gate registered in ci+hygiene, and a save-denying owner launcher plus runbook — with the human-observed session deferred as a `blocking-human` gate
- Sanitized Golden Sun `agb-hle` v2 replay record (harness-terminated at 759,909 cycles) with a hermetic 25-key gate and full mutation coverage
- Machine-checked HLE Libretro session report and gate-wiring docs, with section-scoped doc-claim checks and registration parity against the real core and ci gate files
- Measured the post-fix Arkanoid workload at 20.37–23.86 guest FPS and bound the result to the exact fixture, build, profile, and guest-work counters against the derived 59.7275 Hz cadence, with no threshold.
- Local-only jsmolka lane reports ARM 91 / Thumb 102 / Memory 13 as passed before a named profile stop at the pinned revision, not a full-suite pass, with the lane kept out of CI.
- Thin BGR555LE-to-RGB24 conversion at stride 720 and extent 115,200, proven by an owned-synthetic known-answer test registered as `libfuturo.rgb24` in the ci and asan lanes
- Restored the Phase 21 archive from the `gsd/v4.0-audio` tip and proved the BGR555LE-to-RGB24 conversion against the archived literals through an installed `GameblokeCoreApi` package, with no link, vendored header, GBA profile, or extension-request filing
- The exact v15.0 ceiling, its non-claims, and all three Phase 55 lane records are now machine-checked in ci and hygiene, with both re-profile shapes accepted.
- The v15.0 evidence ceiling is published with the libfuturo RGB24 report and cross-links, and the close-out records green ci/hygiene/diagnostics results, the unchanged `agb` v16 pin, no tag or release, and HLE-25 still `blocking-human`.

---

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
