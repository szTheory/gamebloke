# Phase 34: Ladder Value Assessment - Research

**Researched:** 2026-12-02  
**Domain:** Evidence synthesis, fixture admission, and measured test cost  
**Confidence:** HIGH for recorded outcomes and timing provenance; LOW for unobserved candidate behavior

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Locked evidence and claim boundary
- Assess only the completed Phase 31, 32, and 33 records. Cite each receipt and independent verification report; show stopped, deferred, and no-case outcomes alongside the one measured route.
- Preserve the exact `agb` v16 direct-start, BIOS-none, ROM-only, save-none, peripheral-none profile and each receipt's narrower evidence ceiling.
- Keep repeatability, guest-semantic witness, raw video/audio evidence, host presentation, and route stop reason distinct. Do not derive a machine-accuracy score or infer commercial compatibility from the OSS routes.

#### Cost accounting and diminishing returns
- Report Phase 31's recorded local ARM workflow and route timings with their measurement context. Mark Phase 32/33 candidate setup, build, route, marginal CI, hosted cost, and any unrun step unmeasured rather than estimating them.
- Apply EVID-01's stopping rule to the evidence already reviewed. Promote no new fixture or CI case unless a later scope decision first establishes a distinct behavior gap, admission, independent expected-result provenance, a guest semantic result and negative control, and measured useful cost.
- Retain the NBA LDM/Timer0 boundary as a possible future question with Phase 33's exact reopening gates; do not present it as a measured failure or a currently admitted test.

#### Unknowns and authority gates
- Separate machine-behavior unknowns from missing fixture evidence and from external authority. Identify BIOS/provider or authored BIOS, rights-reviewed commercial-title work, publication, and physical hardware as distinct owner gates.
- State that the assessment does not estimate the size of the commercial compatibility gap.

#### Decided autonomously
- [Evidence presentation] Q: "How should results from completed phases be mapped?" → Selected: "Use one row per phase and link the exact result and verification artifacts, profile, observed behavior, witness, and evidence limit." — the document layout is easy to revise without changing evidence.
- [Evidence presentation] Q: "Should route outcomes be combined into a single compatibility score?" → Selected: "No; keep observed route evidence, deferrals, and no-case decisions distinct." — presentation can be changed locally, while an aggregate score would exceed the accepted evidence contract.
- [Cost accounting] Q: "How should incomplete or unmeasured work affect the cost comparison?" → Selected: "Show measured Phase 31 local values separately and mark other candidate/marginal/hosted costs unmeasured." — a table reformat is reversible and avoids unsupported estimates.
- [Diminishing returns] Q: "Does the current evidence justify another candidate or CI registration?" → Selected: "No; apply Phase 33's no-case disposition and preserve its reopening conditions." — the assessment records an existing decision and creates no implementation commitment.
- [Authority boundaries] Q: "How should the report handle BIOS, commercial-title, publication, and hardware claims?" → Selected: "List each as a separate owner-authority gate and make no commercial-gap estimate." — this follows the fixed EVID-01 boundary and requires no new scope decision.

### the agent's Discretion
Use concise tables and linked evidence to make the assessment easy to audit. No product, rights, profile, or publication choice remains open in this phase.

### Deferred Ideas (OUT OF SCOPE)
No new candidate or recurring CI case is proposed. BIOS support, rights-reviewed commercial-title routes, publication, save behavior, RetroArch GUI, and physical hardware qualification remain outside this assessment and behind their separate gates.
</user_constraints>

Source: [VERIFIED: .planning/workstreams/oss-compatibility-ladder/phases/34-ladder-value-assessment/34-CONTEXT.md:16-38, 69-74]

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| EVID-01 | “The completed ladder reports behavior classes covered, remaining unknowns and authority gates, and measured setup/build/test cost. It stops expanding when the next candidate duplicates evidence, lacks a reliable result, fails fixture admission, or has no named behavior gap. OSS/homebrew results do not claim a small commercial-compatibility gap.” | Use the receipt-by-phase evidence inventory below; preserve the one Phase 31 route's narrower ceiling and Phase 32/33 zero-pass outcomes; account for the fixed-revision local measurements with their provenance and explicit null/unmeasured fields; apply the no-case and reopening criteria from Phase 33. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/REQUIREMENTS.md:44-48] |
</phase_requirements>

## Project Constraints (from AGENTS.md)

- Keep this phase documentary: no candidate, fixture, profile, CI, implementation, or GUI expansion. [VERIFIED: 34-CONTEXT.md:6-10, 56-58]
- Bind every compatibility statement to the exact machine, BIOS mode, cartridge/save/peripheral profile, and evidence; hashes establish identity or repeatability, not rights, hardware truth, or broad compatibility. [VERIFIED: AGENTS.md:33-41, 159-166]
- Separate guest progress/stop reason, logical input, raw video/audio, replay, and host presentation; do not treat a valid or changing frame as semantic gameplay. [VERIFIED: AGENTS.md:93-102; Phase 31 result: 74-81, 83-242]
- Preserve zero fixture passes for refusals, deferrals, missing results, and unrun routes. [VERIFIED: 34-CONTEXT.md:21-28; Phase 32 result: 5-8, 18-31; Phase 33 result: 5-10, 21-35]
- Keep rights, BIOS/provider, publication, and physical hardware authority as separate gates; do not infer them from an open source license, digest, test-suite output, or local-content permission. [VERIFIED: AGENTS.md:33-41, 86-91, 150-166; REQUIREMENTS.md:54-74]

## Summary

**Fact:** The completed evidence set has one admitted, source-built modern rkanoid route under the exact BIOS-none profile, two Phase 32 candidates deferred before candidate materialization/build/run, and a Phase 33 no-case decision with no external test admitted. Phase 31's route-level `smoke-pass` is bounded input-to-valid-frame/replay evidence: the three guest invocations themselves stopped at the cycle budget and the title-menu-to-gameplay semantic witness is absent. [VERIFIED: Phase 31 result: 3-6, 65-81, 83-242; Phase 32 result: 5-31; Phase 33 result: 5-35; Phase 32 verification: 59-64; Phase 33 verification: 52-54, 125-129]

**Measurement:** Only Phase 31 provides candidate route and local ARM workflow timings. Its 114.87-second local workflow includes 553 CTests and an inventory post check; selected per-test durations are observations inside that workflow, not marginal wall-time attribution. Configure/build were not separately timed; the recorded combined 2.51 seconds is derived. Phase 32/33 candidate, marginal CI, and hosted costs are unmeasured. [VERIFIED: Phase 31 result: 268-315; Phase 31 verification: 67, 73-80; Phase 32 result: 24-31; Phase 33 result: 28-55]

**Recommendation:** End fixture expansion for the current scope. Carry the Phase 33 no-case result forward; preserve `bus/128kb-boundary` LDM/Timer0 only as a conditional future hypothesis with its documented admission and result gates. Do not add a fixture, test, or CI registration in the assessment. [INFERENCE from VERIFIED: Phase 33 result: 58-78, 90-113, 301; Phase 33 verification: 52-54, 60-77, 125-129; OWNER DECISION: 34-CONTEXT.md:21-28]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|---|---|---|---|
| Evidence synthesis and claim boundaries | Planning / documentation | — | Phase 34 consumes only completed receipts and independent verification reports; it adds no emulator behavior. [VERIFIED: 34-CONTEXT.md:6-10, 16-28, 56-58] |
| Local cost reconciliation | Evidence records | Validation records | Cost fields come from Phase 31 timing provenance; Phase 32/33 nulls remain unmeasured. [VERIFIED: Phase 31 result: 268-315; Phase 32 result: 24-31; Phase 33 result: 28-55] |
| Candidate stopping decision | Planning / roadmap | Fixture admission policy | Phase 33's no-case receipt and its independent review already apply the candidate gate; Phase 34 reports this disposition. [VERIFIED: Phase 33 result: 90-113, 301; Phase 33 verification: 52-54, 125-129] |

## Evidence Inventory

Inline citations using labels such as `Phase 31 result` resolve to these exact local records: `.planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json`; `.planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-VERIFICATION.md`; `.planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json`; `.planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-VERIFICATION.md`; `.planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-EXTERNAL-TEST-DECISION.json`; and `.planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-VERIFICATION.md`. Each citation also supplies the exact line range.

The profile value is quoted from the profile source of truth: `"profile_version": 16`, `"id": "agb"`, `"machine": "agb"`, `"boot": "direct-start"`, `"bios_provider": "none"`, `"kind": "rom-only"`. [VERIFIED: profiles/agb.json:2-10] Both Phase 31 and Phase 32 receipts additionally record `"save": "none"` and `"peripherals": "none"`; Phase 33 copies the same full route profile. [VERIFIED: Phase 31 result: 65-73; Phase 32 result: 9-17; Phase 33 result: 11-20]

| Phase / outcome | Exact fixture or candidate | Observed behavior / stopping boundary | Semantic, replay, byte, and presentation evidence | Pass accounting and claim ceiling |
|---|---|---|---|---|
| **31 — admitted route** | `"id": "rkanoid-fast-smoke"`, `"commit": "b61cb1e8d6646789c833522a7d3d64adda27581a"`, pinned patch `"patch_sha256": "dab456eb1e2c3e781c183ed5481dc21db53aebc3197abdab208fa9b99a4bc701"`, output `"sha256": "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48"`. [VERIFIED: Phase 31 result: 7-63] | Three fresh processes ran the same bounded sequence twice with Right and once without Right; each reported `"status": "TIMEOUT"`, `"reason": "cycle-budget"`, and `"budget_cycles": 6096200`. Each emitted a `"state": "valid"`, `"byte_length": 76800`, `"epoch": 21` frame. [VERIFIED: Phase 31 result: 83-138, 139-193, 194-239] | Guest semantic state and `"status": "absent"` title-menu-to-gameplay witness are absent. The repeated Right frame digest matches; the no-Right frame digest differs, with `"replay_equal": true` and `"changed_input_differs": true`. This establishes repeatability and changed-input-to-frame response only. Raw audio correctness and original startup timing are unestablished; the headless receipt contains no frontend presentation result. [VERIFIED: Phase 31 result: 74-81, 83-242; Phase 31 verification: 65-67, 106-109] | Receipt says `"route_status": "smoke-pass"`, `"route_passes": 1`, with the exact ceiling `"patched-input-to-video-replay"`. Count this as one admitted route/case result, not three fixture passes or three completed gameplay runs. Retain only the existing ARM registration. [VERIFIED: Phase 31 result: 3-5, 79-81, 268-282; Phase 31 summary: 82-90] |
| **32 — Solar Guard deferred** | `"name": "Solar Guard"`, `"revision": "7418bdbeccbc62366e1abd57526402990973d9a8"`. [VERIFIED: Phase 32 result: 32-43] | Source describes Mission 1 laser collision destroying orbital junk and decrementing the remaining-object count; this remains a source hypothesis. Admission stopped before source/assets were materialized. Blockers include unresolved sample redistribution terms and asset notices, broad package scope, unpinned Butano/toolchain/converter inputs, and unverified exact-profile startup/save/device paths. [VERIFIED: Phase 32 result: 38-50, 62-67; Phase 32 verification: 59] | No guest, input, video, audio, scenario, control, replay, build, or output observation; each corresponding receipt field is `null`. [VERIFIED: Phase 32 result: 18-31; Phase 32 verification: 61] | `"disposition": "deferred"`, `"fixture_passes": 0`, `"ci_registered": false`; no route or CI case. [VERIFIED: Phase 32 result: 5-8, 32-38] |
| **32 — Ghost Capture deferred** | `"name": "Microjam Ghost Capture"`, `"revision": "26a0067d5117828f89503644740a616d9f4e73f1"`; candidate id `"id": "ghost_capture"`. [VERIFIED: Phase 32 result: 79-88] | A moving-target grab is a distinct source hypothesis. Framework SRAM read/clear/write before game selection conflicts with save-none; exact no-SRAM path, package notices, pinned dependencies, and deterministic setup remain unverified. The phase stopped before materialization or patching. [VERIFIED: Phase 32 result: 84-94, 96-113; Phase 32 verification: 60-61] | No guest, input, video, audio, scenario, control, replay, build, or output observation; timings remain null. [VERIFIED: Phase 32 result: 18-31; Phase 32 verification: 61] | Shared Phase 32 receipt records `"fixture_passes": 0` and `"ci_registered": false`; candidate disposition is `"deferred"`. [VERIFIED: Phase 32 result: 5-8, 79-88] |
| **33 — NBA `bus/128kb-boundary` deferred** | `"case_path": "bus/128kb-boundary"`, `"revision": "fbc99140e06f083c0a47612467cfbb02470e56dc"`. [VERIFIED: Phase 33 result: 58-65] | Possible combination: ARM LDM from IWRAM, Timer0, DMA, and Game Pak 128-KiB boundary behavior. Existing local bus, CPU block-transfer, and synthetic DMA tests cover adjacent pieces, not this exact guest combination. The candidate's startup/profile, dependency pins, package/output rights, expected-count provenance, semantic channel, negative control, and cost are missing. [VERIFIED: Phase 33 result: 65-78, 90-113; Phase 33 verification: 68-77] | No candidate route, guest result, input, raw bytes, replay, or candidate control was observed. Source hard-coded expected counts are not an independent hardware oracle. [VERIFIED: Phase 33 result: 34-35, 73-78, 96-105; Phase 33 verification: 60-66] | Candidate disposition is `"disposition": "deferred"` at `"stop_stage": "admission-and-result"`; no fixture pass or registration. Preserve the LDM/Timer0 lead as a future hypothesis only. [VERIFIED: Phase 33 result: 5-10, 60-65, 90-113; Phase 33 verification: 52-54, 77] |
| **33 — NBA `ppu/dispcnt-latch` excluded** | Same pinned NBA source revision. [VERIFIED: Phase 33 verification: 63] | The route calls `VBlankIntrWait()` / SWI and conflicts with BIOS-none; adjacent local PPU-latch behavior does not admit this guest path. [VERIFIED: Phase 33 verification: 63; Phase 33 summary: 77-82] | No candidate route or observed guest result. [VERIFIED: Phase 33 result: 21-35] | Excluded at profile admission; not a failed Gamebloke behavior test. [VERIFIED: Phase 33 verification: 52-54, 63] |
| **33 — NBA `dma/latch` excluded** | Same pinned NBA source revision. [VERIFIED: Phase 33 verification: 64] | Existing `dma.latch` overlaps; the external expected values remain in an open dispute with unknown hardware provenance. [VERIFIED: Phase 33 verification: 64, 75; Phase 33 summary: 79-82] | No candidate route or independent oracle observation. [VERIFIED: Phase 33 result: 21-35] | Excluded for duplicate value and unresolved expected-result provenance. [VERIFIED: Phase 33 verification: 52-54, 64] |
| **33 — jsmolka, mGBA, GBA Eval alternatives excluded** | Individually reviewed candidates named in the Phase 33 decision and independent report. [VERIFIED: Phase 33 verification: 79-85; Phase 33 result: 211-278] | jsmolka overlaps local ARM/Thumb/memory coverage and has named policy stops; mGBA has shared UI/SWI and SRAM assumptions; GBA Eval is a broad wasm/Mesen2 harness with per-ROM rights and adapter/cost mismatch. [VERIFIED: Phase 33 verification: 83-85; Phase 33 result: 211-278] | No new admitted Gamebloke guest result or candidate route. GBA Eval runtime figures are upstream descriptions, not Gamebloke measurements. [VERIFIED: Phase 33 result: 21-35, 268-278; Phase 33 verification: 66, 79-85] | Excluded for duplicate local coverage, profile/scope mismatch, or harness mismatch; none adds a currently eligible case. [VERIFIED: Phase 33 verification: 79-85, 125-129] |
| **33 — Phase 32 candidates carried forward** | Solar Guard and Ghost Capture from Phase 32. [VERIFIED: Phase 33 result: 282-299] | Their exact Phase 32 blockers remain; Phase 33 explicitly carried them forward without retesting. [VERIFIED: Phase 33 result: 282-299; Phase 33 verification: 86-87] | No new guest observation or route. [VERIFIED: Phase 33 result: 34-35, 282-299] | Still two Phase 32 deferrals with zero fixture passes; Phase 33 has `"disposition": "no-case"`, `"selected_case": null`, `"fixture_passes": 0`, and `"new_recurring_cases": 0`. [VERIFIED: Phase 33 result: 5-10, 282-301] |

## Cost Accounting

| Cost item | Recorded result | Measurement meaning and limitation |
|---|---:|---|
| Phase 31 fixed-revision local ARM workflow | `"arm_workflow_seconds": 114.87`; verification reports 553/553 tests, no failures/skips, inventory post check 1/1. [VERIFIED: Phase 31 result: 268-292; Phase 31 verification: 67, 73-80] | Measured on Darwin arm64 using an existing diagnostics-arm build tree and host-locked toolchain; 84 locked source files were fetched fresh, guest build and three processes were fresh, and CTest used two jobs. Worktree included unrelated pre-existing Libretro edits, which are not attributed to this route. [VERIFIED: Phase 31 result: 283-292] |
| Phase 31 configure/build | `"configure_build_seconds": 2.51` combined derived value; `"configure_seconds": null`, `"build_seconds": null`. [VERIFIED: Phase 31 result: 294-310] | Derived by subtracting test and post times from workflow wall time; configure and build were not timed separately. Do not call this directly measured configure or build time. |
| Phase 31 test and post work | `"test_seconds": 112.31` + `"post_seconds": 0.05` = `"test_post_seconds": 112.36`. [VERIFIED: Phase 31 result: 274-281, 294-303] | Full-lane elapsed components; not emulator throughput. |
| Phase 31 selected route and admission test | `"selected_route_seconds": 18.2752`; `"admission_control_seconds": 5.406` within full workflow. [VERIFIED: Phase 31 result: 274-282] | Per-test JUnit values, not incremental workflow wall time. Do not add them to the workflow wall figure or treat them as marginal candidate cost. |
| Phase 31 setup/source import | `"serial_diagnostic_setup_seconds": 53.72`; separate importer run `"source_import_seconds": 4.18`. [VERIFIED: Phase 31 result: 294-315] | Serial diagnostic setup and separately timed source intake have different scope. Neither is a per-candidate estimate for Phases 32/33. |
| Phase 31 targeted final rerun | `"route_seconds": 20.7739` + `"admission_control_seconds": 5.27279`; `"ctest_wall_seconds": 26.06`. [VERIFIED: Phase 31 result: 244-266] | Separate retest after final controls; report separately from the `"arm_workflow_seconds": 114.87` full workflow. It is not additive marginal CI cost. |
| Phase 31 hosted lane | `"hosted_seconds": null`; hosted timing unmeasured. [VERIFIED: Phase 31 result: 287-301] | No hosted setup, build, test, artifact, or workflow time was observed. |
| Phase 32 candidate setup/build/route/workflow | `"setup": null`, `"build": null`, `"route": null`, `"workflow": null`; receipt explicitly says not measured. [VERIFIED: Phase 32 result: 24-31] | No candidate source/assets were materialized, built, or run. The 37/37 Phase 7–12 CTests were a prior-phase regression gate, not a candidate result or candidate route cost. [VERIFIED: Phase 32 summary: 91-97; Phase 32 validation: 71-75] |
| Phase 33 candidate, marginal CI, hosted cost | `"setup": null`, `"build": null`, `"route": null`, `"workflow": null`, `"marginal_candidate_cost_seconds": null`, `"hosted_cost_seconds": null`. [VERIFIED: Phase 33 result: 28-55] | No candidate was materialized or run and no CI was registered. Validation was documentary; its fabricated-pass negative control validates receipt accounting only, not guest behavior. [VERIFIED: Phase 33 verification: 89-113] |
| GSD plan elapsed durations | Phase 31 13 min, Phase 32 16 min, Phase 33 11 min. [VERIFIED: Phase 31 summary: 73-76; Phase 32 summary: 73-88; Phase 33 summary: 39-61] | These are plan/phase work durations, not emulator setup, candidate build/route, or hosted CI cost. Keep them out of the candidate cost comparison. |

## Stopping Rule and Recommendation

**Recommendation:** No new fixture or recurring CI case. The next recorded candidate, NBA `bus/128kb-boundary`, remains deferred at admission/result: it has a source-described potentially distinct LDM/Timer0 combination but lacks a pinned transitive build/startup path, full exact-profile proof, reviewed package/output rights and generated header/logo, independent expected-value provenance, machine-readable semantic outcome, meaningful guest negative control, candidate run, and measured cost. The decision's own `"disposition": "no-case"` and zero counts are therefore the current evidence-backed stopping point. [VERIFIED: Phase 33 result: 58-113, 301; Phase 33 verification: 52-54, 60-77, 125-129]

**Conditional future hypothesis:** The LDM/Timer0 lead can be reconsidered only after the exact reopening evidence in the receipt is satisfied: pin the source, all dependencies/startup/compiler and recipe; prove the BIOS-none/save-none/peripheral-none profile; review package and output rights/header/logo; establish expected-value provenance; supply a source-grounded machine-readable result and guest negative control; then run and measure the exact bounded route. That later decision must still show a distinct useful recurring failure signal. Until then this is not a measured Gamebloke failure, admitted fixture, or hardware observation. [VERIFIED: Phase 33 result: 107-113; Phase 33 verification: 62, 66, 77]

**Adversarial check against overclaiming/double counting:** Do not count Phase 31's three fresh guest invocations as three route passes; the receipt says one `route_passes` while each invocation independently has a cycle-budget stop and no semantic witness. Do not call Phase 31's smoke-pass a completed game or semantic gameplay result. Do not add per-test durations, targeted rerun time, serial setup, and the full workflow into one synthetic cost: they are overlapping or differently scoped measurements. Do not count Phase 32's two deferred candidates or Phase 33's excluded/deferred candidates as fixture passes; the receipts show zero. Do not call Phase 32's existing regression suite or Phase 33's fabricated-receipt control a candidate guest run. Do not treat source constants, a valid frame, digest agreement, or another emulator/test suite as independent hardware truth. [VERIFIED: Phase 31 result: 3-5, 83-242, 268-315; Phase 32 result: 5-31; Phase 32 verification: 61; Phase 33 result: 5-10, 21-35, 301; Phase 33 verification: 66, 104-113]

## Remaining Unknowns and Authority Gates

### Machine behavior and evidence gaps

- **Observed limit:** The route demonstrates only patched-startup timed-input-to-raw-frame response and replay for the pinned rkanoid image. A semantic title-menu-to-gameplay transition, original startup timing, audio correctness, host/frontend presentation, and interactive playability were not established. [VERIFIED: Phase 31 result: 74-81, 83-242; Phase 31 verification: 65-67, 106-109]
- **Unobserved homebrew hypotheses:** Solar Guard's shooter event and Ghost Capture's grab interaction were not run. Their profile/runtime behavior remains unknown in the exact profile; Ghost Capture's reviewed framework SRAM path conflicts with save-none. [VERIFIED: Phase 32 result: 30-31, 38-50, 84-94; Phase 32 verification: 59-61]
- **Unobserved integration candidate:** NBA's LDM/Timer0/Timer0-boundary combination is a potential evidence gap only. Existing local bus/CPU/DMA checks cover adjacent named behaviors and do not independently establish physical hardware behavior or this composite guest result. [VERIFIED: Phase 33 result: 65-78; Phase 33 verification: 68-77]
- **Scope ceiling:** These observations do not estimate commercial compatibility and do not establish broad GBA compatibility or hardware accuracy. [VERIFIED: REQUIREMENTS.md:44-48, 59-64; AGENTS.md:38-41]

### Owner-authority gates

| Gate | What remains separate | Evidence needed before a later scope |
|---|---|---|
| BIOS/provider or authored BIOS | New BIOS-aware profile/provider, replacement BIOS fixture, or authored BIOS code remains behind separate G4/G5 owner decisions. Local authorization to inspect/use one exact BIOS runtime file does not authorize profile/support implementation or public distribution. [VERIFIED: REQUIREMENTS.md:54-58, 70-73; AGENTS.md:200-207] | Owner decisions plus source, profile, provider, license, and result-contract review; any authored BIOS-stub work retains its separate G4 gate. |
| Commercial-title rights and compatibility | A commercial-compatibility claim needs a separately authorized, rights-reviewed title and a bounded exact-profile route. Local owner-file authorization does not allow public CI, upload, commit, or redistribution; Phase 34 does not use that local content. [VERIFIED: REQUIREMENTS.md:59-61, 70; AGENTS.md:33-41, 183-192] | Rights-reviewed title and route, exact machine/BIOS/cart/save/peripheral state, guest/frame/host observations, and permitted use. No compatibility-gap size estimate is supported here. |
| Publication | A measured local artifact does not itself authorize publication or release. [VERIFIED: AGENTS.md:150-157] | Owner/publication authority after artifact contents, rights, package readiness, and qualification are reviewed. |
| Physical hardware | Emulator tests, published expectations, or agreement with another emulator are not physical-hardware evidence. [VERIFIED: REQUIREMENTS.md:62-64; AGENTS.md:38-41, 86-91] | Separately authorized physical hardware access and independent evidence tied to the specific behavior. |

## Standard Stack

No external package or implementation stack is required for this documentary assessment. Use the existing Markdown phase records, machine-readable JSON receipts, profile definition, and test inventory as the evidence inputs. [VERIFIED: 34-CONTEXT.md:45-58; Phase 31 result: 1-6; Phase 32 result: 1-8; Phase 33 result: 1-10]

### Alternatives Considered

| Instead of | Could use | Tradeoff |
|---|---|---|
| One compatibility or value score | One row per phase/outcome with exact receipt links and separate evidence dimensions | An aggregate would erase differing claim ceilings and treat deferrals as measured behavior; the locked decision explicitly rejects a combined score. [VERIFIED: 34-CONTEXT.md:30-38] |
| New candidate measurement | Existing receipts and Phase 33 no-case disposition | New candidate work is outside Phase 34 and would repeat admission/experiment work rather than assess the completed ladder. [VERIFIED: 34-CONTEXT.md:6-10, 21-28] |

**Installation:** None.

## Architecture Patterns

### Recommended assessment flow

```mermaid
flowchart LR
  R31[Phase 31 result + independent verification] --> N[Normalize profile and evidence units]
  R32[Phase 32 deferral + independent verification] --> N
  R33[Phase 33 no-case + independent verification] --> N
  N --> B[Behavior, stop, replay, bytes, presentation table]
  N --> C[Measured vs unmeasured cost table]
  B --> D[Apply stopping rule to current candidate]
  C --> D
  D --> A[Assessment with authority gates and bounded claims]
```

This is a documentary flow only. Do not add a candidate source import, build, guest run, CI registration, or GUI action. Keep source observations, measurements, inferences, recommendations, and unknowns clearly labeled. [VERIFIED: 34-CONTEXT.md:6-10, 16-28, 56-58; Phase 33 verification: 89-113]

### Assessment row pattern

Use one row per phase or distinct candidate disposition with these fields: exact fixture/revision; exact profile; observed guest state or stop boundary; semantic witness; repeatability; raw bytes; host presentation; fixture-pass count; claim ceiling; receipt and independent-verification references. Leave a field `unmeasured` when the receipt has no observation. [RECOMMENDATION based on VERIFIED: 34-CONTEXT.md:16-24, 30-38, 45-54; Phase 31 result: 65-81; Phase 32 result: 18-31; Phase 33 result: 21-35]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---|---|---|---|
| Overall compatibility score | Weighted or averaged score across different route ceilings | Separate phase/outcome rows | A score would overstate the one patched route and convert deferrals into apparent compatibility evidence. [VERIFIED: 34-CONTEXT.md:16-19, 30-35] |
| Marginal candidate cost | Estimate by subtracting test-case values or copying Phase 31 timings to another candidate | Receipt's explicit measured/null fields | Per-test time is not marginal workflow wall time; Phase 32/33 candidate costs are explicitly null. [VERIFIED: Phase 31 result: 268-315; Phase 32 result: 24-31; Phase 33 result: 28-55] |
| Semantic result or hardware oracle | Infer gameplay from a non-black/different frame, source constants, or suite output | Preserve absent witness and expected-value provenance gates | Those signals do not independently show semantic gameplay or physical hardware truth. [VERIFIED: Phase 31 result: 74-81, 83-242; Phase 33 result: 73-78; AGENTS.md:38-41] |
| Candidate or rights re-audit | Reopen Phase 32 candidates or import another corpus during assessment | Carry forward the exact deferred/no-case decisions and reopening evidence | Assessment scope is completed records only; a later scope decision must first clear admission. [VERIFIED: 34-CONTEXT.md:6-10, 21-28, 69-74; Phase 33 result: 282-301] |

**Key insight:** The ladder reduced uncertainty chiefly about fixture admission and the exact evidence ceiling of one headless route; the later phases established that no second fixture currently satisfies the accepted evidence and admission rules. This is a decision about current ladder value and test readiness, not a measurement of machine-wide compatibility. [INFERENCE from VERIFIED: Phase 31 verification: 64-71; Phase 32 verification: 59-64; Phase 33 verification: 52-54, 125-129]

## Common Pitfalls

1. **Route pass becomes gameplay claim.** The receipt's route-level smoke pass coexists with per-process cycle-budget stops and absent semantic state. Keep both facts visible. [VERIFIED: Phase 31 result: 3-5, 74-81, 83-242]
2. **Repeat invocations become multiple fixture passes.** Three independent runs are observations supporting replay/change-input comparison; the receipt's route count is one. [VERIFIED: Phase 31 result: 3-5, 83-242]
3. **Per-test timings become marginal CI cost.** The 18.2752 s route and 5.406 s admission values sit inside the 114.87 s workflow; candidate marginal and hosted values are unmeasured. [VERIFIED: Phase 31 result: 268-315; Phase 33 result: 40-55]
4. **Deferral becomes incompatibility.** Solar Guard lacks complete admission evidence and Ghost Capture conflicts with save-none; neither was run under Gamebloke. [VERIFIED: Phase 32 result: 30-31, 38-50, 84-94]
5. **A source expectation becomes hardware truth.** The LDM/Timer0 case has hard-coded counts whose independent provenance is unknown. Keep it a conditional lead. [VERIFIED: Phase 33 result: 73-78, 90-113]
6. **Open source or hash becomes permission.** Rights are specific to packaged inputs and output; a matching digest only binds identity. [VERIFIED: AGENTS.md:33-41, 159-166; Phase 33 result: 76-78]
7. **Homebrew route becomes commercial-gap estimate.** This ladder has no separately authorized, rights-reviewed commercial-title route. Do not estimate the commercial gap. [VERIFIED: REQUIREMENTS.md:44-48, 59-74]

## Assumptions Log

No factual assumptions are needed for the assessment: candidate outcomes and measured values are taken from the completed receipts and independently checked against their verification reports. The future LDM/Timer0 case is explicitly a hypothesis in the source receipt, not an assumed result. [VERIFIED: Phase 33 result: 58-78, 301; Phase 33 verification: 52-54, 60-77]

## Open Questions

No Phase 34 product, profile, rights, or publication decision remains open in the locked context. The evidence gaps below remain unknown and should stay visible rather than be resolved by inference:

1. Can a source-preserving semantic witness and distinguishing control be established for the rkanoid menu-to-gameplay transition? [VERIFIED: Phase 31 result: 74-81]
2. Can a later-scope route resolve Solar Guard's complete asset/sample terms, pinned build inputs, exact-profile startup, and source-grounded checkpoint, or prove a reviewed Ghost Capture single-game path with no SRAM access and deterministic semantics? [VERIFIED: Phase 32 result: 38-67, 84-113]
3. Can the NBA LDM/Timer0 counts gain independent expected-result provenance and an admitted, structured guest result/control under the unchanged profile? [VERIFIED: Phase 33 result: 73-78, 107-113]

These do not block writing the assessment; any experiment or authority decision belongs to a later authorized scope. [OWNER DECISION: 34-CONTEXT.md:6-10, 21-28, 69-74]

## Validation Architecture

Nyquist validation is enabled. The phase itself is documentary, so validation should verify artifact consistency and claim boundaries without invoking an emulator or candidate workflow. Prior work used one-off Python standard-library receipt checks, pass-accounting negative controls, protected fixture/inventory comparisons, and scoped whitespace checks; these are precedent, not candidate tests. [VERIFIED: .planning/config.json:20-25, 31-34; Phase 32 validation: 20-24, 37-52, 71-75; Phase 33 verification: 102-113]

| Requirement | Behavior | Test type | Automated check direction | Existing? |
|---|---|---|---|---|
| EVID-01 | Every report row links exact evidence; all outcomes and zero-pass counts reconcile; costs distinguish measured values, derived values, and unmeasured values; stopping and authority claims match receipts. [VERIFIED: REQUIREMENTS.md:44-48; 34-CONTEXT.md:16-28] | Documentary consistency | Add a scoped one-off validator to parse the Phase 31–33 receipts, assert the common profile and explicit pass/null fields, confirm Phase 31 one-route accounting and no candidate registrations, then check rendered report references and `git diff --check`. Do not run emulator tests or candidate commands. [RECOMMENDATION based on VERIFIED: Phase 32 validation: 37-52, 71-75; Phase 33 verification: 102-113] | Prior receipt-check patterns exist; use the plan to define the Phase 34-specific validation contract. [RECOMMENDATION based on VERIFIED: Phase 32 validation: 37-52; Phase 33 verification: 89-113] |

## Security Domain

Security enforcement remains enabled. This phase creates no runtime input surface, dependency, fixture, or package. Treat the cited candidate descriptions and rights declarations as untrusted source observations; preserve the separation between source license, exact packaged/output rights, owner authority, and permission to publish. Phase 32's security review identifies candidate metadata as untrusted and prohibits materialization before admission. [VERIFIED: .planning/config.json:49-51; Phase 32 security: 14-26; AGENTS.md:159-166]

| ASVS area | Applies to this phase | Control |
|---|---|---|
| V2 Authentication | No | No user authentication behavior is added. |
| V3 Session Management | No | No session or host account is used by the assessment. |
| V4 Access Control | No new product access control | Maintain the existing owner-authority and scope gates; no new service boundary is introduced. |
| V5 Input Validation | Documentary integrity only | Validate receipt structure, quoted discrete values, source references, and zero/null accounting; do not materialize candidate input. |
| V6 Cryptography | No new cryptographic behavior | Report existing digests only for artifact identity/replay; never treat hashes as rights or independent expected-result provenance. [VERIFIED: AGENTS.md:33-41; Phase 31 result: 29-54] |

## Sources

### Primary project records

- `.planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json` — exact fixture/profile, guest observations, route pass, cost provenance, and CI disposition.
- `.planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-VALIDATION.md`, `31-01-SUMMARY.md`, `31-VERIFICATION.md` — measured workflow checks and independent claim-ceiling verification.
- `.planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json` — Solar Guard and Ghost Capture deferrals, zero-pass accounting, null observations/costs, and reopen conditions.
- `.planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-VALIDATION.md`, `32-01-SUMMARY.md`, `32-VERIFICATION.md` — documentary validation, no candidate execution, and independent 4/4 verification.
- `.planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-EXTERNAL-TEST-DECISION.json` — no-case decision, candidate inventory, null timings, and exact reopen conditions.
- `.planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-VALIDATION.md`, `33-01-SUMMARY.md`, `33-VERIFICATION.md` — documentary negative control, no runtime execution, and independent no-case verification.

### Scope and source-of-truth files

- `.planning/workstreams/oss-compatibility-ladder/phases/34-ladder-value-assessment/34-CONTEXT.md` — locked evidence, cost, scope, and authority boundaries.
- `.planning/workstreams/oss-compatibility-ladder/REQUIREMENTS.md:44-74` and `ROADMAP.md:87-96` — EVID-01 and separate BIOS, commercial-title, publication, and hardware gates.
- `profiles/agb.json:2-10` — current named `agb` profile identity.
- `AGENTS.md:33-41, 86-102, 150-166, 183-207` — compatibility claim limits, human authority gates, rights boundaries, and narrow local-content permissions.

## Metadata

**Confidence breakdown:**
- Evidence inventory: HIGH — receipts and independent reports state exact observations, deferrals, and no-case accounting.
- Cost accounting: HIGH for Phase 31 recorded values and their provenance; unmeasured for Phase 32/33 candidate costs, marginal CI, and hosted costs.
- Machine implications: LOW beyond the exact Phase 31 route; all other guest behaviors are unrun hypotheses or component-level evidence.

**Research date:** 2026-12-02  
**Valid until:** Revisit only if a receipt changes or a later scope decision admits new evidence; this is a static documentary synthesis.
