# Phase 33: Targeted External Test Decision — Research

**Researched:** 2026-12-02  
**Domain:** Case-level GBA guest test admission and recurring CI value  
**Confidence:** MEDIUM

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

### Target behavior
- Derive a candidate from a specific uncovered behavior in the current inventory and evidence receipts; suite size or popularity is not evidence of a gap.
- Treat an existing component test as coverage of its named behavior. A guest-ROM case needs to add a distinct cross-component failure signal or an independently observable behavior, not merely repackage the same assertion.
- If no eligible named gap remains, record a no-case decision and the evidence that rules out each considered route.

### Profile and admission
- Keep the existing `agb` / direct-start / BIOS-none / ROM-only version 16 profile with `save=none` and no peripherals.
- Require a pinned source revision, exact packaged files and notices, build/toolchain inputs, generated header/logo review, no-save/device path review, and an observable result before any candidate is materialized, built, or run.
- Treat missing or ambiguous rights, startup, profile, or expected-result evidence as a deferral; do not use a digest or public suite inclusion as permission.

### Result and recurring cost
- A qualifying case needs a source-grounded semantic result and a meaningful negative control; record raw video/audio bytes separately from guest progress and repeatability.
- Measure setup, build, route, and full workflow separately, then compare the distinct recurring failure signal and measured cost with the existing ARM diagnostics lane.
- Promote at most one case to the existing lane when every gate passes. Add no new CI lane and no broad corpus dependency for this decision.

### Decided autonomously
- [Target behavior] Q: "What gap warrants this phase's external case?" → Selected: "Only a named behavior not already established by current tests, unless a distinct guest integration signal is demonstrated." — the evidence comparison can be revised before any fixture or CI change.
- [Profile and admission] Q: "Which machine profile is in scope?" → Selected: "Keep the existing BIOS-none, save-none, peripheral-none `agb` profile." — this carries forward the owner's accepted milestone scope and requires no migration.
- [Result and recurring cost] Q: "What happens when no candidate passes or adds distinct value?" → Selected: "Record the blockers and add no fixture or CI registration." — this is the fail-closed milestone rule and can be revisited in a later phase.

### the agent's Discretion
- Use the existing candidate and suite research as the starting pool, then inspect only the exact test case and source paths that could change the no-case recommendation.
- Prefer a documentary deferral over new source imports, dependencies, or guest runs when any admission prerequisite is unresolved.

### Deferred Ideas (OUT OF SCOPE)
- BIOS boot, replacement BIOS or authored BIOS code, commercial ROM testing, save support, unsupported peripherals, RetroArch GUI testing, physical hardware qualification, and any estimate of the commercial compatibility gap remain outside this phase.
- Wholesale corpus adoption remains out of scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| OSS-01 | At most one external test-ROM case is promoted to recurring CI when it covers a named behavior not already established by existing tests, has a source-grounded result and meaningful negative control, and fits the current BIOS-none profile; otherwise its incompatibility or lack of distinct value is recorded without broad-suite adoption. | Compare exact pinned cases against named current tests, Phase 31 evidence and the `agb` profile; record a no-case disposition because no candidate currently clears the observable-result and admission gates. |
</phase_requirements>

## Summary

**Primary recommendation:** Plan a no-case decision record for Phase 33. Keep recurring CI unchanged and record zero new fixture passes. The pinned NBA `bus/128kb-boundary` ROM has a possible guest-level LDM-at-boundary signal, but its current source path depends on unpinned devkitARM/libgba inputs and only reports screen text; the reviewed evidence does not establish a machine-readable result, a meaningful negative control, exact output header/logo status, or no-BIOS startup. These gaps prevent admission under the locked conditions. [CITED: NBA pinned case source](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/bus/128kb-boundary/source/main.c), [CITED: NBA pinned Makefile](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/bus/128kb-boundary/Makefile)

The other direct NBA probe, `ppu/dispcnt-latch`, explicitly calls `VBlankIntrWait`, which libgba implements as BIOS `SystemCall(5)`; it therefore fails the BIOS-none constraint. NBA `dma/latch` is a BIOS-free lead at source level, but its claimed per-channel behavior is the already open `disp-dma-latch` dispute, and Gamebloke already has a named `dma.latch` component test. Its test-source expectations have no recorded hardware provenance, so it cannot settle that dispute or provide a stronger recurring oracle. The reviewed mGBA, jsmolka and GBA Eval candidates do not provide a better exact case that fits the current runner and profile. [CITED: NBA DISPCNT source](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/ppu/dispcnt-latch/source/main.c), [CITED: libgba BIOS-call header](https://github.com/devkitPro/libgba/blob/master/include/gba_systemcalls.h), [VERIFIED: registry/disputes.json:5-16], [VERIFIED: tests/inventory/ci.txt:935]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Candidate source/build admission | Test harness and CI | Fixture manifest | A candidate must be refused before build or use when source, build, rights, profile, or output identity is not admitted; Phase 31 provides the existing admission-first pattern. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:64-69] |
| Guest behavior execution | Core / machine | Headless runner | The machine executes one exact guest under `agb`; the runner reports guest state separately from raw frame/audio bytes. [CITED: docs/evidence-contract.md](../../../../../../docs/evidence-contract.md) |
| Semantic and byte observation | Headless runner | CTest gate | A candidate needs a source-grounded guest result plus applicable raw output and a distinguishing control; hashes alone establish repeatability. [CITED: docs/evidence-contract.md](../../../../../../docs/evidence-contract.md) |
| Recurring-case selection | CMake/CTest lane | Requirement decision record | Register at most one case only after distinct recurring failure signal and measured cost are known; this phase recommends no registration. [CITED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-REQUIREMENTS.md:39-43] |

## Project Constraints (from AGENTS.md)

- Preserve the phase's BIOS-none, direct-start, ROM-only, save-none, peripheral-none profile; commercial content, BIOS inputs or implementation, owner content, RetroArch GUI, and physical hardware work are out of scope. [OWNER CONSTRAINT: AGENTS.md; 33-CONTEXT.md]
- Keep the deterministic machine separate from host services; use the existing headless core and small adapters. Do not add a second lane or adopt a broad suite for this decision. [OWNER CONSTRAINT: AGENTS.md; 33-CONTEXT.md]
- Admit external fixtures only after exact source scope, build inputs, artifact identity, license/notices, permitted use, BIOS, save, peripheral and generated-header/logo review. A digest proves identity, not permission. [OWNER CONSTRAINT: AGENTS.md; 33-CONTEXT.md]
- Do not claim hardware accuracy from another emulator or test suite. Describe exact behavior, profile and test evidence, and keep unresolved results visibly unqualified. [OWNER CONSTRAINT: AGENTS.md; docs/profile-agb.md]
- Add recurring CI only for a distinct recurring failure class at measured useful cost. Give it a meaningful negative control; show missing/skipped results; measure setup, build, route and full-workflow cost separately. [OWNER CONSTRAINT: AGENTS.md; 33-CONTEXT.md]
- Use fresh bounded machine state and deterministic input. Report guest progress, raw output, and presentation as separate observations; hashes establish repeatability unless backed by an independent oracle. [OWNER CONSTRAINT: AGENTS.md]
- Treat upstream source and fixture data as untrusted and rights-bearing. Do not materialize, build, or run a case before the admission gates pass; keep source/artifact scratch isolated and clean it after any later authorized work. [OWNER CONSTRAINT: AGENTS.md; 33-CONTEXT.md]
- Check for a pinned container lane before installing a missing compiler/SDK. Prefer a small dependency tree and measure any new dependency against its maintenance, platform, license and supply-chain cost. [OWNER CONSTRAINT: AGENTS.md]

## Candidate Evidence and Disposition

### Current profile and evidence

The profile source contains the exact values `"profile_version": 16`, `"id": "agb"`, `"machine": "agb"`, `"boot": "direct-start"`, `"bios_provider": "none"`, and `"kind": "rom-only"`. The Phase 31 receipt additionally records `"save": "none"` and `"peripherals": "none"`. [VERIFIED: profiles/agb.json:3-10; .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json:65-72]

Phase 31 passed its exact patched modern-rkanoid source-built route and retained the claim ceiling `"patched-input-to-video-replay"`; its receipt records `"semantic": "absent"` for each observed run. This establishes one BIOS-none guest input-to-frame replay route, not a specific cartridge-boundary or scanline-latch result. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json:74-90; .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:64-67]

`bus.waitcnt.boundary` is already in the literal CI inventory, whose exact row is `"bus.waitcnt.boundary bus,core,unit"`. Its implementation checks reads immediately before, at, and after 128-KiB thresholds in each of the three Game Pak windows and widths of 1, 2 and 4 bytes. The source quotes the current model values as `nonsequential_cycles[3] = { UINT64_C(5), UINT64_C(5), UINT64_C(5) }` and `sequential_cycles[3] = { UINT64_C(3), UINT64_C(5), UINT64_C(9) }`; the profile explicitly labels the 128-KiB mapping secondary/community and hardware qualification `UNKNOWN`. [VERIFIED: tests/inventory/ci.txt:42; tests/bus_test.c:10970-11050; docs/profile-agb.md:586-599]

The existing deterministic DMA integration also crosses that source boundary and records its evidence ceiling verbatim: `"PASS determinism.phase9.boundary: 128 KiB source transition forces N under WAITCNT 0x0000/0x0014; provenance=GBATEK-3.06 hardware=UNKNOWN prefetch=unmodeled (%" PRIu64 "/%" PRIu64 " source cycles)\n"`. Its claim is explicitly synthetic DMA integration, not a physical-hardware observation. [VERIFIED: tests/determinism_test.c:1517-1570, 4417-4447]

`ppu.latch` is also already in CI. It checks writes before/on/after a sampled row boundary and compares the resulting pixels, including a same-cycle control. The inventory value is `"ppu.latch bus,core,ppu,unit"`. [VERIFIED: tests/inventory/ci.txt:1124; tests/bus_test.c:8849-9021]

### Pinned NBA cases

| Exact case | Source observation and profile fit | Overlap / admission disposition |
|------------|-----------------------------------|---------------------------------|
| `bus/128kb-boundary`, Codeberg `fbc99140e06f083c0a47612467cfbb02470e56dc` | Its source measures Timer0 around an IWRAM ARM LDM and DMA increment/decrement reads near cartridge window and 128-KiB boundaries, then calls `test_expect` with hard-coded expected counts. This creates a possible distinct guest-level CPU block-transfer-plus-timer signal. No `VBlankIntrWait` or explicit SWI appears in the case main, but it calls `consoleDemoInit()` and its build depends on external libgba/startup code; exact BIOS-free direct-start behavior is unverified. The case main does not establish a complete no-save or no-peripheral path through those dependencies. [CITED: NBA pinned `main.c`](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/bus/128kb-boundary/source/main.c), [CITED: NBA pinned `test.c`](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/lib/source/test.c) | The bus timing assertion overlaps `bus.waitcnt.boundary`; its DMA portion overlaps the existing synthetic Phase 9 DMA boundary integration. LDM-in-guest timed by Timer0 remains a possible gap, but `test_expect` renders text through `printf`; there is no source-defined mailbox or structured outcome, and the route supplies no distinct negative control. The source contains expected counts, but the upstream tree does not establish their provenance against hardware. [VERIFIED: tests/bus_test.c:10970-11050; tests/determinism_test.c:1517-1570, 4417-4447] [ASSUMED] |
| `ppu/dispcnt-latch`, same pinned revision | The source changes BG0, forced blank, WIN0 and OBJ enable bits in an HBlank callback and calls `VBlankIntrWait()` in its loop. The README describes a per-scanline display-register test and points to `expected.png`. libgba's BIOS-call header implements `VBlankIntrWait` as `SystemCall(5)`. [CITED: NBA pinned `main.c`](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/ppu/dispcnt-latch/source/main.c), [CITED: NBA pinned README](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/ppu/dispcnt-latch/README.md), [CITED: devkitPro libgba BIOS-call header](https://github.com/devkitPro/libgba/blob/master/include/gba_systemcalls.h) | Exclude under BIOS-none. Its scanline-visible register behavior is adjacent to the existing `ppu.latch` component coverage; source output is visual, and the HBlank/VBlank IRQ/SWI route is incompatible with the locked current profile. No profile or BIOS change is in scope. [VERIFIED: tests/inventory/ci.txt:1124; 33-CONTEXT.md] |
| `dma/latch`, same pinned revision | Source expects separate channel latches and halfword replication, and ends by printing test metrics. It does not directly call `VBlankIntrWait`; its startup and console library path still require review. Save and peripheral paths are not established. [CITED: NBA pinned `main.c`](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/dma/latch/source/main.c) | Gamebloke already registers `dma.latch`, while the registry entry quotes `"id": "disp-dma-latch"` and `"status": "open"`. Its source note says the test asserts per-channel behavior, while expected-value provenance is unstated and hardware provenance unknown. Re-running it in CI would enforce one side of the unresolved dispute without resolving it; exclude. [VERIFIED: tests/inventory/ci.txt:935; registry/disputes.json:5-16] |

**Build and rights common to the NBA cases:** each inspected case Makefile requires `DEVKITARM`, includes `$(DEVKITARM)/gba_rules`, and links `-lmm -lgba`; the 128-KiB and DMA-latch Makefiles also compile shared `../../lib/source`. These inputs are not pinned in those Makefiles. The repository licenses source under BSD-3-Clause, but the upstream tree also contains prebuilt `.gba` artifacts; no candidate bytes were inspected, so actual output header/logo contents and binary permitted-use status remain unverified. [CITED: NBA pinned 128-KiB Makefile](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/bus/128kb-boundary/Makefile), [CITED: NBA pinned DISPCNT Makefile](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/ppu/dispcnt-latch/Makefile), [CITED: NBA pinned DMA-latch Makefile](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/dma/latch/Makefile), [CITED: NBA BSD-3-Clause license](https://codeberg.org/nba-emu/hw-test/raw/commit/fbc99140e06f083c0a47612467cfbb02470e56dc/LICENSE)

### Other reviewed candidates

- **jsmolka/gba-tests:** the current local-only route already runs pinned ARM, Thumb and memory guest inputs with its own result registers; the BIOS ROM is metadata-only. Re-adoption would duplicate existing case coverage and does not create a new CI-safe fixture. [CITED: .planning/research/v10-open-gba-compatibility/TEST-SUITES.md; docs/jsmolka-source-audit.md]
- **mGBA suite:** the reviewed pinned suite uses shared interactive selection/UI and VBlankIntrWait, includes BIOS math/SWI paths, and declares SRAM, with selected-case save behavior unverified. It is not an exact BIOS-none case under this profile. [CITED: .planning/research/v10-open-gba-compatibility/TEST-SUITES.md; pinned source links in that review]
- **GBA Eval:** the reviewed candidate is a broad wasm-ABI differential benchmark with mixed per-ROM terms and a Mesen2 reference, rather than a single direct-start case that the existing Gamebloke runner can consume. Its published README grades a `.wasm` candidate. It is not a materially stronger case-level fit for this requirement. [CITED: .planning/research/v10-open-gba-compatibility/TEST-SUITES.md; GBA Eval README](https://github.com/mechanize-work/gba-eval/tree/e39dc39598968a972ccd173e5c216c3bd6ca6da8)
- **Solar Guard and Ghost Capture:** Phase 32 reviewed stronger game-level hypotheses: Solar Guard's Mission 1 shooter collision and Ghost Capture's moving-target grab. Its source record quotes `"revision": "7418bdbeccbc62366e1abd57526402990973d9a8"` for Solar Guard and `"revision": "26a0067d5117828f89503644740a616d9f4e73f1"` for Ghost Capture. The decision record explicitly says `"fixture_passes": 0` and `"ci_registered": false`; no source/assets were materialized, and no build or route was produced. Solar Guard is deferred because packaged sample terms, notices, reproducible inputs, generated header/logo, and exact `agb` startup/save/device behavior were unresolved. Ghost Capture is not a BIOS-free/save-none alternative because its framework reads SRAM and may clear/write it before game selection; its exact package terms/build and device path also remain unresolved. Solar Guard's BIOS behavior was not established, so neither candidate can currently be described as a BIOS-free alternative. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json:3-5, 30-50, 80-94, 108-113; .planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-VERIFICATION.md:59-61]

## Standard Stack

### Core

| Existing component | Purpose | Why use it |
|--------------------|---------|------------|
| CMake + CTest | Register and run the existing project test inventory and conditional gates. | The current inventory is a literal snapshot of CTest registrations; if a future case qualifies, reuse the existing ARM diagnostics lane rather than creating another lane. [VERIFIED: CMakeLists.txt:998-1074; tests/inventory/ci.txt:42, 935, 1124] |
| Existing headless runner and result contract | Execute a bounded guest route and separate semantic mailbox, raw output, and run status. | Phase 31 already uses this route and admission pattern; do not add a new frontend or screen OCR path. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:86-102; docs/evidence-contract.md:90-110] |
| Existing fixture manifest and source-lock pattern | Bind exact source/build/rights/profile policy before import or execution. | The Phase 31 gate refuses identity or policy mismatches before source import. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:64, 86-92] |

### Supporting

None for the recommended no-case outcome; do not install or add packages. If a future review reopens an exact candidate, first pin all of that candidate's toolchain, libraries, startup/runtime inputs, and build scripts. The current NBA Makefiles require devkitARM/libgba/libmm, which is a separate dependency set from Gamebloke's existing xPack ARM compiler lock. [CITED: NBA pinned Makefiles; VERIFIED: toolchain/arm-none-eabi.lock:1-5]

## Architecture Patterns

### Conditional evidence flow

```mermaid
flowchart LR
  Gap[Named uncovered behavior] --> Source[Exact pinned source and package scope]
  Source --> Admit{Rights, profile, build and startup admitted?}
  Admit -- no --> Record[No-case record, zero fixture passes]
  Admit -- yes --> Build[Locked source build]
  Build --> Run[Fresh bounded agb route]
  Run --> Observe[Semantic result plus raw outputs]
  Observe --> Control[Meaningful failing negative control]
  Control --> Cost[Measure setup, build, route and full lane]
  Cost --> Promote{Distinct useful recurring signal?}
  Promote -- no --> Record
  Promote -- yes --> ExistingLane[At most one registration in existing ARM lane]
```

This is the phase's recommended decision order, not evidence that any candidate has passed it. The locked context requires all admission gates before materialization and requires a semantic outcome plus a negative control before CI promotion. [OWNER CONSTRAINT: 33-CONTEXT.md]

### Recommended project structure

Keep this phase's artifact in its existing Phase 33 planning directory. If the no-case path is selected, add only the decision record and verification evidence; leave `tests/fixtures/manifest.json`, CMake registration, workflows and the literal inventory unchanged. If a future phase qualifies a case, mirror the Phase 31 separation among manifest row, source lock, notice, admission gate, result receipt and CI selection. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:82-102; OWNER CONSTRAINT: 33-CONTEXT.md]

### Pattern: case-level decision record

Record each considered exact case with its immutable revision and file scope, named behavior, local test overlap, BIOS/SWI/startup path, save/peripheral path, expected-result origin, semantic observation, output/header/logo status, license/notices, measured or explicitly unmeasured costs, disposition, zero-pass count, and exact reopening evidence. Phase 32 is the existing model for explicit blockers and reopening evidence; it records `"disposition": "deferred"`, `"fixture_passes": 0`, and `"ci_registered": false`. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json:2-17]

### Anti-patterns to avoid

- Do not add a case because the suite is popular, large, or called a hardware test; only a named uncovered behavior matters. [OWNER CONSTRAINT: 33-CONTEXT.md]
- Do not turn screen pixels or an image digest into semantic success. Use an existing source-grounded result signal and report frame/audio bytes separately. [VERIFIED: docs/evidence-contract.md:90-110; OWNER CONSTRAINT: AGENTS.md]
- Do not resolve `disp-dma-latch` by selecting the NBA expectation as if it were a hardware capture. Its current registry entry explicitly keeps expected-value hardware provenance unknown. [VERIFIED: registry/disputes.json:5-16]
- Do not add a new CI lane, broad corpus, or unpinned devkitPro dependency for one case. [OWNER CONSTRAINT: 33-CONTEXT.md; CITED: NBA pinned Makefiles]

## Don't Hand-Roll

| Problem | Don't build | Use instead | Why |
|---------|------------|-------------|-----|
| Semantic guest outcome | OCR or a screenshot classifier for `PASS` text | Existing result/mailbox contract; if the selected source cannot expose a reliable source-grounded signal, defer it. | The evidence contract has a machine-readable semantic observation; raw frame hashes alone prove repeatability, not meaning. [VERIFIED: docs/evidence-contract.md:90-110] |
| Fixture admission | A one-off unchecked shell download/build | Phase 31 admission-first manifest/source-lock gate and bounded supervisor | It binds exact source and policy before materialization and has refusal/cleanup controls. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:64, 86-102] |
| Broad suite conversion | Importing all of mGBA, NBA or GBA Eval | One exact case after a named gap and admission review | Candidate-level profile, startup, rights and result conditions differ, and broad adoption is explicitly out of scope. [OWNER CONSTRAINT: 33-CONTEXT.md; CITED: .planning/research/v10-open-gba-compatibility/TEST-SUITES.md] |

**Key insight:** The 128-KiB probe could add a CPU LDM guest/timer check that Gamebloke has not named directly, but the current source does not deliver the evidence contract or build identity needed to make that a trustworthy recurring check. Record the lead and exact reopen conditions instead of converting an unresolved candidate into a fixture pass. [VERIFIED: tests/bus_test.c:10970-11050; tests/determinism_test.c:1517-1570, 4417-4447; CITED: NBA pinned case source]

## Common Pitfalls

### Pitfall 1: Re-labeling overlap as new coverage

**What goes wrong:** A second suite is added even though its named bus/PPU/DMA property already has a current component check.  
**Why it happens:** The external ROM has a stronger “hardware test” label or produces a different screenshot.  
**How to avoid:** State the exact unique assertion; for the 128-KiB case, the only plausible increment is an LDM guest sequence measured with Timer0. The bus-boundary quote and DMA boundary signal already exist locally.  
**Warning signs:** The decision cites number of cases or raw visual difference instead of a failure class. [VERIFIED: tests/bus_test.c:10970-11050; tests/determinism_test.c:1517-1570, 4417-4447; CITED: NBA pinned case source]

### Pitfall 2: Treating third-party expected output as hardware evidence

**What goes wrong:** Expected constants become a hardware-accuracy claim without a traceable capture or vendor source.  
**Why it happens:** The repo is named `hw-test`, or expected values appear in code.  
**How to avoid:** Label the result as a third-party test-source expectation and keep hardware qualification `UNKNOWN` unless an independent hardware source is supplied.  
**Warning signs:** No measurement method or capture provenance is recorded. [VERIFIED: docs/profile-agb.md:413-415, 586-599; registry/disputes.json:5-16]

### Pitfall 3: Hidden BIOS behavior in support code

**What goes wrong:** A case is called BIOS-free because its main test looks simple, while the shared UI/runtime requires a BIOS call.  
**Why it happens:** BIOS calls live in libgba helpers or startup code.  
**How to avoid:** Audit the full selected call path and dependencies before claiming direct-start compatibility. `ppu/dispcnt-latch` visibly calls `VBlankIntrWait`; the 128-KiB case calls `consoleDemoInit`, whose exact transitive startup path is not pinned here.  
**Warning signs:** HBlank/VBlank callbacks, `VBlankIntrWait`, `SystemCall`, or unpinned libgba startup. [CITED: NBA pinned DISPCNT and 128-KiB source; devkitPro libgba BIOS-call header]

### Pitfall 4: Treating source license as output permission

**What goes wrong:** BSD source terms are assumed to cover an upstream or generated `.gba` binary and any included logo/header bytes.  
**Why it happens:** A binary artifact is present in a public repository.  
**How to avoid:** Inspect and bind the exact generated output and notices after source admission; do not infer public CI use from repository inclusion. This research did not inspect or materialize any candidate binary.  
**Warning signs:** No artifact-level header/logo result or permitted-use row exists. [CITED: NBA pinned BSD-3 license and case tree; OWNER CONSTRAINT: AGENTS.md]

### Pitfall 5: Using workflow wall time as marginal case cost

**What goes wrong:** The Phase 31 full ARM workflow is reported as the new fixture's added time.  
**Why it happens:** The existing suite is expensive, and the route's own per-test time is easy to confuse with end-to-end marginal workflow time.  
**How to avoid:** Measure setup, build, route and full-workflow time separately and keep the Phase 31 values as comparison context only. The Phase 31 summary's exact measurement text is: `It took 114.87 seconds wall time; the route and controls took 18.2752 and 5.406 seconds in the full-run JUnit.` It explicitly says marginal contribution is unmeasured. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-01-SUMMARY.md:88; 31-VERIFICATION.md:67, 80]

## Code Examples

No new implementation code or package APIs are recommended for the no-case outcome. If a future exact case is admitted, the planner should reference the existing Phase 31 admission and result patterns rather than create a second observer or runner. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:86-102]

## State of the Art

| Earlier approach | Current approach | Impact |
|-----------------|------------------|--------|
| Adopt a whole test suite or compare aggregate counts. | Admit at most one exact case tied to a named uncovered behavior and measured recurring cost. | Prevents overlapping tests and broad compatibility claims; this is the locked v10 scope. [CITED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-REQUIREMENTS.md:39-48; ROADMAP.md Phase 33-34] |
| Treat matching output hashes as proof of correctness. | Keep semantic guest result, raw bytes and replay equality separate. | Phase 31 proves patched input-to-video replay only and reports no semantic witness. [VERIFIED: docs/evidence-contract.md:90-110; 31-RKANOID-RESULT.json:74-80] |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | [ASSUMED] The inspected NBA 128-KiB README/source do not establish whether its numeric Timer0 expectations came from physical hardware; treat them only as third-party source expectations unless additional provenance is produced. | Candidate evidence | A documented hardware capture could increase the case's independent value, though it would still require admission and a semantic control. |
| A2 | [ASSUMED] `consoleDemoInit()` and the compiler runtime may contain BIOS, save, or device behavior not visible in the case main; no transitive no-BIOS/no-save proof is available from the unpinned build inputs. | Candidate evidence | The candidate could fail the BIOS-none/save-none profile after dependency audit. |
| A3 | [ASSUMED] The exact source-built `.gba` output may contain a standard header/logo or other material whose public CI use is not covered by the source license; no candidate output bytes were inspected. | Candidate evidence | Rights or output-format review could exclude the candidate regardless of its behavior value. |

## Open Questions

The following external facts remain unknown; Phase 33 records a bounded no-case disposition without treating those facts as resolved.

1. **Unknown:** A whole pinned devkitARM/libgba/libmm toolchain and startup path has not been established for `bus/128kb-boundary`, and exact BIOS-none/direct-start/save-none/peripheral-none fit is unverified.
   **Phase 33 disposition:** Admission is blocked and no case is selected. This records missing proof, not proof that the candidate is incompatible.
   **Reopen with:** A pinned build and startup dependency set plus reviewed evidence that the exact current profile is honored without BIOS, save, or unsupported-device access.
2. **Unknown:** The current source has not been shown to expose a source-grounded machine-readable result and a meaningful failing control while preserving the tested behavior.
   **Phase 33 disposition:** The semantic-result/control gate is not met; do not count a fixture pass or promote it to CI.
   **Reopen with:** A source-preserving result channel tied to the tested behavior and a control that demonstrably fails when the behavior is absent.
3. **Unknown:** The provenance of the Timer0 expected values and the exact output header/logo, notices, package contents, and permitted-use status remain unverified.
   **Phase 33 disposition:** The oracle/rights gate is not met; keep the case excluded without inferring that the output is either permitted or prohibited.
   **Reopen with:** Expected-result provenance and an exact reviewed output/package record covering header/logo identity, applicable notices, license terms, and permitted CI use.
4. **Unknown:** No fresh route was admitted, so guest outcome, distinct recurring failure signal, and setup/build/route/full-workflow cost have not been measured.
   **Phase 33 disposition:** Execution and cost measurement are intentionally unperformed; decline recurring-CI promotion for this phase. This is not a claim that a future admitted run would fail or be too costly.
   **Reopen with:** Only after items 1–3 pass, run one fresh bounded route with the semantic result/control and measure setup, build, route, and full-workflow time separately against the existing ARM lane.

**Reopening rule:** Reconsider only the single `bus/128kb-boundary` case when the listed profile/admission, semantic result/control, expected-result provenance, and output-rights conditions are met; only then measure a bounded route and recurring value. Until then, retain the no-case disposition, zero fixture passes and no CI changes. `ppu/dispcnt-latch` remains excluded unless a later owner decision changes the BIOS/profile boundary; `dma/latch` remains excluded while its expected-value hardware provenance is unknown. [OWNER CONSTRAINT: 33-CONTEXT.md; VERIFIED: registry/disputes.json:5-16]

## Environment Availability

Candidate build dependencies were checked without building or materializing a candidate. They are not needed for the recommended documentary no-case route.

| Dependency | Required by | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| `make` | NBA per-case Makefile | Yes | GNU Make 3.81 [VERIFIED: shell probe, 2026-12-02] | — |
| `arm-none-eabi-gcc` | GBA compilation | Yes | GCC 16.2.0 on PATH [VERIFIED: shell probe, 2026-12-02]; Gamebloke's locked xPack archive is 15.2.1-1.1 [VERIFIED: toolchain/arm-none-eabi.lock:1-5] | Existing compiler alone does not supply the candidate's required devkitARM rules and libraries. |
| `DEVKITARM` / `gba_rules` | NBA case build | No | `DEVKITARM` unset; no repository-pinned devkitPro lane found [VERIFIED: shell probe and repository search, 2026-12-02] | None in the current project. A pinned container/toolchain would be needed before a candidate build. |
| `libgba`, `libmm` / `mmutil` | NBA case build/UI | Not available through the expected environment | `LIBGBA` and `DEVKITPRO` unset; `mmutil` not found [VERIFIED: shell probe, 2026-12-02] | None in the current project. |

**Missing dependencies with no fallback:** `DEVKITARM`/`gba_rules` and the linked libgba/libmm environment block a reproducible NBA candidate build in the current setup. This does not block a no-case record.

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | Existing CMake/CTest project suite; no new framework or test-ROM case recommended. [VERIFIED: CMakeLists.txt:998-1074] |
| Config file | `CMakePresets.json` and existing CMake test registrations. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:14-19] |
| Quick check | `git diff --check` for the decision artifact and confirmation that no fixture, CMake, workflow or inventory registration changed. |
| Full suite | `cmake --workflow --preset ci` is the existing full workflow; it is not required to validate a documentation-only no-case record. Phase 31's diagnostics ARM workflow measured 114.87 seconds, so it is not a sub-30-second Nyquist command. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/milestones/v10.0-phases/31-modern-rkanoid-route/31-VERIFICATION.md:67, 80] |

### Phase Requirement → Validation Map

| Requirement | Behavior | Validation | Automated command | File exists? |
|-------------|----------|------------|-------------------|--------------|
| OSS-01 | One exact candidate is selected only when a distinct named behavior and all profile/admission/result/negative-control conditions pass; otherwise the no-case reason and zero fixture passes are recorded. | Source/receipt comparison plus review of the no-case decision record and unchanged CI inventory. | `git diff --check`; existing inventory checker in the full workflow if implementation files change. The substantive source judgment is not machine-derivable. | Existing evidence exists; a Phase 33 decision record is the planned deliverable. |

### Sampling Rate

- Per task: validate the touched decision artifact and changed-file scope.
- Phase gate: verify OSS-01 evidence and keep any candidate without a complete result/admission record at zero passes.
- No owner UAT is needed for an objectively documented no-case outcome; rights/profile authority remains a separate human gate only if a future case needs it. [OWNER CONSTRAINT: AGENTS.md]

### Wave 0 Gaps

None for the recommended no-case path. Do not create candidate source locks, ROM artifacts, or a new test until a named case passes the reopening conditions.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard control |
|---------------|---------|------------------|
| V2 Authentication | No | No user authentication or accounts in this phase. |
| V3 Session Management | No | No sessions or cookies in this phase. |
| V4 Access Control | Yes | Admission must refuse unreviewed source/artifact use; retain the existing manifest-first gate. [VERIFIED: Phase 31 verification, lines 64 and 86-92] |
| V5 Input Validation | Yes | Treat future upstream code, generated images and result values as untrusted; validate extents and result schema before state mutation or pass accounting. [OWNER CONSTRAINT: AGENTS.md; docs/evidence-contract.md] |
| V6 Cryptography | Limited | Use existing SHA-256 identity checks only; do not treat digests as permission or correctness. [CITED: docs/evidence-contract.md:9-12, 145-149] |

### Known Threat Patterns

| Pattern | STRIDE | Standard mitigation |
|---------|--------|---------------------|
| Source ref or build dependency moves while a candidate is admitted | Tampering | Pin exact revisions and toolchain inputs; refuse before import/build if identity differs. [VERIFIED: Phase 31 verification, lines 64 and 86-92] |
| Upstream binary or generated header contains rights-bearing bytes | Elevation of use / Repudiation | Review exact package contents, license/notices and logo/header status; do not infer rights from an upstream download or digest. [OWNER CONSTRAINT: AGENTS.md] |
| BIOS/SWI or save access is hidden behind helper/library code | Tampering / Information disclosure | Audit selected call paths and dependencies; preserve the BIOS-none/save-none profile. `VBlankIntrWait` is an explicit BIOS call in the excluded DISPCNT case. [CITED: NBA pinned source; devkitPro libgba BIOS-call header] |
| Screen-only expected output is counted as a guest pass | Spoofing | Require a source-grounded semantic signal, explicit status and a distinguishing negative control; keep raw video separate. [CITED: docs/evidence-contract.md:90-110; OWNER CONSTRAINT: 33-CONTEXT.md] |

## Sources

### Primary and authoritative

- [NBA hw-test pinned revision fbc99140e06f083c0a47612467cfbb02470e56dc](https://codeberg.org/nba-emu/hw-test/src/commit/fbc99140e06f083c0a47612467cfbb02470e56dc) — exact case source, Makefiles, expected-output README and BSD-3-Clause license were read from pinned paths; no ROM or candidate source was materialized locally.
- [devkitPro libgba `gba_systemcalls.h`](https://github.com/devkitPro/libgba/blob/master/include/gba_systemcalls.h) — confirms the API body for `VBlankIntrWait`; the NBA candidate Makefiles do not pin this dependency revision.
- Local Gamebloke authority files: `profiles/agb.json`, `tests/bus_test.c`, `tests/determinism_test.c`, `tests/dma_test.c`, `registry/disputes.json`, `tests/inventory/ci.txt`, `docs/profile-agb.md`, `docs/evidence-contract.md`, and Phase 31/32 receipts and verification reports. Each in-repo discrete value cited above was read this session and quoted verbatim beside the claim.

### Existing reviewed candidate research

- [GBA Source-Built Test Suite Review](../../../../../research/v10-open-gba-compatibility/TEST-SUITES.md) — pinned candidate pool and previously audited build/profile/rights constraints for jsmolka, mGBA, NBA and GBA Eval.
- [Phase 32 decision record](../32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json) — existing explicit blocker/zero-pass/reopening pattern.
- [GBA Eval pinned repository](https://github.com/mechanize-work/gba-eval/tree/e39dc39598968a972ccd173e5c216c3bd6ca6da8) — broad wasm-candidate evaluation; used only to check whether the reviewed pool includes a more direct case-level alternative.

## Metadata

**Confidence breakdown:**
- Candidate source behavior: MEDIUM — exact pinned source was inspected, but runtime behavior was not built or run. [CITED: NBA pinned sources]
- Current Gamebloke overlap/profile: HIGH — current inventory, profile, tests, dispute registry and receipts were read directly. [VERIFIED: cited local files]
- Rights, header/logo and candidate runtime fit: LOW — exact build output and transitive library/startup path were not inspected, as required by the no-materialization boundary. [ASSUMED: Assumptions Log]
- Cost comparison: HIGH for Phase 31 measured values; LOW for every unrun candidate cost. [VERIFIED: Phase 31 summary/verification; 32-HOMEBREW-DECISION.json]

**Research date:** 2026-12-02  
**Valid until:** 2027-01-01 for stable local test coverage; recheck upstream candidate pins and dependency sources before any future admission.
