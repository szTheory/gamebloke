# Roadmap: Gamebloke

## Milestones

- 📋 **v10.0 OSS and Homebrew Compatibility Ladder** — Phases 31–34 are proposed for roadmap review. See the [milestone context](MILESTONE-CONTEXT.md), [requirements](REQUIREMENTS.md), and [research](../../research/v10-open-gba-compatibility/SUMMARY.md).

## v10.0 — OSS and Homebrew Compatibility Ladder

Use a small set of source-built GBA fixtures to reduce named uncertainties about
machine behavior. All execution uses the headless `agb` direct-start,
BIOS-none, ROM-only profile. Commercial content, BIOS files and implementation,
save access, and RetroArch GUI interaction are outside this scope. The blocked
[v9.0 route](../drill-dozer-startup-route/ROADMAP.md) has its own restart criteria.

Each candidate must add a distinct observable behavior or recurring failure
class, have a reliable result and pass fixture admission. Recurring CI promotion
also requires measured cost and a distinct regression signal. A refusal,
deferral, or run that stops short of its expected result contributes zero
fixture passes. Use only the conditional choices described below. When none
can satisfy the stopping rule, complete the remaining decisions from the
available evidence and move to the value assessment without adding fixtures.

## Phases

- [x] **Phase 31: Modern rkanoid Route** - Finish the pinned route and establish fixture admission and evidence reporting at the level the route supports. (completed 2026-12-02)
- [x] **Phase 32: Genre-Distinct Homebrew** - Qualify one distinct homebrew checkpoint or record why the second route is deferred. (completed 2026-12-02)
- [x] **Phase 33: Targeted External Test Decision** - Promote at most one exact BIOS-free test case if a named uncovered behavior warrants it. (completed 2026-12-02)
- [x] **Phase 34: Ladder Value Assessment** - Account for distinct evidence and measured cost and decide whether another fixture is justified. (completed 2026-12-02)

## Phase Details

### Phase 31: Modern rkanoid Route

**Goal**: A developer can reproduce and interpret the pinned modern rkanoid route, with admission enforced before recurring CI use and an evidence ceiling supported by the run.
**Depends on**: Nothing (first workstream phase).
**Requirements**: FIX-01, FIX-02, HOME-01
**Success Criteria** (what must be TRUE):

1. A developer can identify the immutable modern-only source scope, exact fast-start patch, build recipe and pinned toolchain, resulting image digest, license and notices, intended permitted use, BIOS mode, save and peripheral behavior, and generated header/logo status. A missing or mismatched admission record is refused before fixture use in a recurring CI job. A prerequisite that prevents the approved build or run produces a report naming the blocker, the checks that could not run, and the absence of a route pass.
2. For a runnable image, fresh bounded runs of the exact source-built artifact report the `agb` profile and version, BIOS-none and ROM-only mode, the timed logical input and guest stop or progress, and complete-frame validity and raw-frame digest. The report identifies the title-entry input and Right control and compares both repeated input and changed input to establish the applicable repeatability and input-to-video evidence.
3. A machine-readable title-menu-to-gameplay witness is reported only if it observes the transition without changing the substantive guest route and a control can distinguish the transition from an unchanged scene. If that observation is unavailable, the report names the missing witness and limits a successful route to input-to-video and replay evidence for the patched build. It states which behavior remains unestablished, including original startup timing and audio correctness.
4. The recurring-CI disposition records the distinct failure class and measured added cost for an eligible promotion, or records which admission, outcome, or cost condition prevents promotion. The same admission and reporting rules govern any later promoted route in this milestone.

**Plans:** 1/1 plans complete

Plans:
- [x] 31-01-PLAN.md — Enforce modern rkanoid admission, verify bounded headless evidence and decide existing ARM CI placement.

### Phase 32: Genre-Distinct Homebrew

**Goal**: A developer can reproduce one source-built checkpoint for a genre and guest behavior distinct from rkanoid, or see which prerequisite prevents the second route.
**Depends on**: Phase 31's admission and evidence contract and rkanoid disposition.
**Requirements**: HOME-02
**Success Criteria** (what must be TRUE):

1. Solar Guard is audited first for a named shooter behavior beyond Phase 31's evidence. The decision reports findings and unresolved questions for packaged source and asset terms and notices, pinned engine and build inputs, reproducible output, profile fit, and absence of save-file access and unsupported device requirements. An individually selected Microjam game is eligible only if Solar Guard is unsuitable and the selected game adds distinct evidence and independently meets the same conditions, including its framework's persistence and its packaged asset scope.
2. For an eligible candidate, a developer can replay one fixed, bounded scenario from fresh headless state and see a source-confirmed semantic input/result checkpoint, applicable byte-level outputs, and a negative control that distinguishes the expected action from an unchanged state. A failed or stopped run records the observed boundary and leaves the checkpoint unverified.
3. If neither eligible route can add meaningful evidence or satisfy its prerequisites, the decision records the failed condition for each candidate assessed, any check excluded by the stopping rule, and the evidence that could reopen the choice. The second route remains deferred with zero fixture passes.

**Outcome (2026-12-02):** The second route is deferred with zero fixture passes and no CI registration. Solar Guard is blocked by unresolved sample terms and unpinned build inputs; the conditional Ghost Capture fallback conflicts with the save-none profile because its framework accesses SRAM before game selection. See the [Phase 32 decision record](phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json) for excluded checks and reopening evidence.

**Plans:** 1/1 plans complete

Plans:
- [x] 32-01-PLAN.md — Document both admission blockers and verify the zero-pass deferral.

**Phase verification:** Passed 4/4 must-haves; Phase 33 is current and ready to plan. See the [Phase 32 verification report](phases/32-genre-distinct-homebrew/32-VERIFICATION.md).

### Phase 33: Targeted External Test Decision

**Goal**: A developer can trace one narrowly selected external regression check to a named gap in existing evidence, or see why the ladder adds no external case.
**Depends on**: Phase 32's measured result or deferral, and the current Gamebloke coverage inventory.
**Requirements**: OSS-01
**Success Criteria** (what must be TRUE):

1. The decision names the exact uncovered behavior and the existing evidence that leaves it untested, or records that no gap warrants a case. A possible case is assessed for startup, BIOS/SWI, save and device assumptions, source and asset terms, generated header/logo, and the provenance of its expected result under the current profile.
2. If a case qualifies, a developer can reproduce its single source-built route and see the source-grounded machine-readable expected outcome, a failing negative control, and its measured cost. Recurring CI promotes at most one such case under the Phase 31 admission contract.
3. If the stopping rule or any prerequisite rules out promotion, the record shows the specific reason and zero new recurring cases. A run that stops before the expected outcome, or has a missing result, contributes zero fixture passes.

**Outcome (2026-12-02):** No external case qualifies under the current `agb` v16 BIOS-none, save-none, peripheral-none profile. The possible ARM LDM/Timer0 boundary signal remains a hypothesis because the pinned startup/build path, exact profile fit, output rights, expected-value provenance, structured result, and guest negative control are not established. Phase 33 recorded zero fixture passes and no CI registration; candidate observations and costs remain unmeasured. See the [decision receipt](phases/33-targeted-external-test-decision/33-EXTERNAL-TEST-DECISION.json) and [independent verification](phases/33-targeted-external-test-decision/33-VERIFICATION.md).

**Plans**: 1/1 plans complete
- [x] 33-01-PLAN.md

**Phase verification:** The independent review passed the no-case decision's 3 roadmap success criteria. The post-verification handoff is now recorded; see the [Phase 33 verification report](phases/33-targeted-external-test-decision/33-VERIFICATION.md).

### Phase 34: Ladder Value Assessment

**Goal**: The owner can tell where the ladder reduced uncertainty and whether another candidate would add enough evidence to justify its cost.
**Depends on**: The route and admission dispositions from Phases 31–33, including any deferrals.
**Requirements**: EVID-01
**Success Criteria** (what must be TRUE):

1. The assessment maps each observed behavior to its exact fixture, profile, and result where available. It presents repeatability, semantic evidence, and routes that stopped or remained deferred, along with measured setup, build, and test costs for completed work. Unrun steps are visible as unmeasured.
2. The assessment applies the stopping rule to the next candidate and records the outcome with evidence. Duplication, lack of a reliable observable result, failed admission, or absence of a named gap ends expansion. If a distinct opportunity remains, it is recorded with the evidence needed to reconsider it at a later scope decision.
3. The report identifies remaining machine behavior unknowns and the authority needed for separate BIOS, rights-reviewed commercial-title, publication, and physical hardware work. Its claims are bounded to the exact observed OSS/homebrew routes and make no estimate of the size of the commercial compatibility gap.

**Plans**: 1/1 plans complete
- [x] 34-01-PLAN.md

**Outcome (2026-12-02):** The ladder assessment concludes that the existing Phase 31 homebrew route is the only admitted route, Phases 32–33 add zero candidate passes, and no new fixture or CI case is justified. The claim remains limited to the recorded BIOS-none `agb` v16 evidence, with no commercial compatibility-gap estimate. See the [assessment](phases/34-ladder-value-assessment/34-LADDER-ASSESSMENT.md) and [independent verification](phases/34-ladder-value-assessment/34-VERIFICATION.md).

**Phase verification:** Independent review passed all 9 roadmap and plan truths and resolved all report-relative evidence links.

## Progress

Phases proceed in order. A documented deferral can supply the input to the
next decision. An actual fixture run requires its applicable permissions and
admission evidence.

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 31. Modern rkanoid Route | 1/1 | Complete    | 2026-12-02 |
| 32. Genre-Distinct Homebrew | 1/1 | Complete    | 2026-12-02 |
| 33. Targeted External Test Decision | 1/1 | Complete    | 2026-12-02 |
| 34. Ladder Value Assessment | 1/1 | Complete    | 2026-12-02 |
