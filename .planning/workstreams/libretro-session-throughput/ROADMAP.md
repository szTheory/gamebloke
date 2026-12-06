# Roadmap: Gamebloke

## Milestones

- ✅ **v12.0 Arkanoid Gameplay Witness** — Phases 39–41 (shipped 2026-12-05); [archive](../arkanoid-gameplay-witness/milestones/v12.0-ROADMAP.md)
- 🚧 **v13.0 Session Measurement and In-Game Throughput** — Phases 42–44 (in progress)

## Phases

- [x] **Phase 42: Libretro Session Instrumentation** — headless Libretro consumer reports real-time ratio, frames, duplicates and audio queue counters; validator has a failing control (completed 2026-12-05)
- [x] **Phase 43: In-Game Profile and Bounded Fix** — new in-game profile harness, promote-or-stop decision at the 20% leaf bar, at most one bounded change per promoted leaf (completed 2026-12-06)
- [x] **Phase 44: Golden Sun Stop Attribution** — local, owner-authorized trace names the first stop and records the options it opens for G4 (completed 2026-12-06)

## Phase Details

### Phase 42: Libretro Session Instrumentation

**Goal**: A machine-checkable Libretro session report says how fast the built core actually runs the Arkanoid fixture against real time, and what it does when it cannot keep up, without claiming playability or audible output.
**Depends on**: Nothing (v12.0 shipped)
**Requirements**: SESS-01, SESS-02, SESS-03, SESS-04
**Success Criteria** (what must be TRUE):
  1. Running the headless Libretro consumer on the Arkanoid fixture through the built core prints JSON with the real-time ratio, frames delivered, and duplicate-frame count.
  2. The same JSON reports audio frames produced against consumed, plus queue underrun and overrun counters.
  3. The session validator passes the real run (it reaches IN_GAME per the Phase 40 oracle) and fails a throttled or stalled control run; both outcomes run in CTest.
  4. The docs state what the core does when it runs slower than real time, and make no playability, audible-output, or frontend-qualification claim.
**Verification direction**: Fully automated (consumer, validator, negative control in CTest); no human gate, because no subjective or frontend judgment is claimed.
**Plans**: 6/6 plans complete
- [x] 42-01-PLAN.md — tracer: SYSTEM_RAM export and consumer front end proven by probe on the real image, then run loop, sampling and a printed JSON report
- [x] 42-02-PLAN.md — oracle run-index judge and validator, then supervised gate: rebuild pinned image, pass run, digest and facts binding, replay determinism, local receipt
- [x] 42-03-PLAN.md — owner-approved narrowing of the local owner pin (LIVE_UNCHECKED) for the adapter only, with tests and mutation control
- [x] 42-04-PLAN.md — negative controls: offline synthetic twin with cycle-anchored audio identity, stalled, early-press, throttled, sink-starved, corrupted image
- [x] 42-05-PLAN.md — register both tests in the diagnostics ARM group, inventory, DISABLED branch
- [x] 42-06-PLAN.md — docs in verification.md and verify.md (slower-than-real-time behavior, session report, gates) plus machine-checked no-claim ceiling

### Phase 43: In-Game Profile and Bounded Fix

**Goal**: The in-game workload has a retained profile, and a decision record either promotes one bounded fix on evidence or stops with an honest "no cheap win".
**Depends on**: Phase 42
**Requirements**: PROF-01, PROF-02, PROF-03, PROF-04
**Success Criteria** (what must be TRUE):
  1. A new, non-owner-pinned harness samples at least 3 s of in-game guest time in two or more captures, each bound to the receipt and driver digest; the title-workload `tests/gates/phase36_profile.py` is not repurposed.
  2. A decision record names the top leaves and promotes or stops against the 20% leaf bar, reflecting whether the leaf repeats across captures.
  3. If a leaf is promoted, one bounded change per leaf keeps guest cycles and digests identical, at least 6 matched Release pairs report the spread, and the claim names this fixture, host and profile only. If no leaf clears the bar, the phase ends with the recorded "no cheap win" and no code change; PROF-03 is then recorded as not triggered.
  4. CI stays characterization-only: no speed threshold is added.
**Stop rule**: If no leaf clears 20% of sampled time, or it does not repeat across captures, stop at the decision record. PROF-03 is conditional.
**Verification direction**: Automated receipt binding, digest and guest-cycle equality checks, and a matched Release measurement; no human gate.
**Plans**: 9/9 plans complete
- [x] 43-01-PLAN.md — tracer: driver epoch cap raise plus one real in-game capture under sample(1), then driver and image binding, guest-work equality and the private receipt
- [x] 43-02-PLAN.md — hermetic unit tests with negative controls for the report parser, identity binding and capture orchestration, plus validate-receipt
- [x] 43-03-PLAN.md — CI registration of the one hermetic unit test (inventory row, Phase 41 coupling), registration and no-threshold checks
- [x] 43-04-PLAN.md — decision record validator (recomputed verdict, mutation controls) and the record generator
- [x] 43-05-PLAN.md — three local 190-epoch captures, tracked 43-DECISION.md and its CTest unit test
- [x] 43-06-PLAN.md — conditional PROF-03 gate (not-triggered branch proves no src/ diff), compare and build-variant instruments for the promote branch
- [x] 43-07-PLAN.md — conditional bounded fix for the memmove leaf with identical guest work, full suites and at least 6 matched ABBA pairs
- [x] 43-08-PLAN.md — conditional bounded fix for the bzero leaf after the first is measured, same rules
- [x] 43-09-PLAN.md — in-game profile section in docs/verification.md, docs claim check, phase gate

### Phase 44: Golden Sun Stop Attribution

**Goal**: The owner's Golden Sun black screen is attributed to a named first stop, reported as separate observations, so the owner can make the deferred G4 decision on evidence. Sequenced last because it needs no throughput work and its output is a decision input, not a code change.
**Depends on**: Nothing (v12.0 shipped)
**Requirements**: TRACE-01, TRACE-02, TRACE-03
**Success Criteria** (what must be TRUE):
  1. A local run of the owner's Golden Sun file under the existing authorization (BIOS-none, no saves, host-prevented save access) reports loader admission, guest stop reason, valid-frame status, and presentation as four separate observations.
  2. The record names the first SWI number (or other stop) and any save-device access, with the exact build and profile.
  3. A decision note lists the options this evidence opens for G4 and adds no BIOS or HLE code; no game bytes, BIOS, or saves enter source control or CI.
  4. If host-enforced save denial cannot be established before launch, the run is recorded as blocked rather than executed.
**Boundaries**: Local-only, existing owner authorization only; regular `.gba` files directly in `private/owner-roms/gameplay-test/`; no BIOS or save files; G4 stays deferred until the owner reads the decision note.
**Human gate** (`blocking-human`): The G4 BIOS/HLE choice is owner authority over authored BIOS-stub code; this phase prepares the options and does not decide.
**Verification direction**: Automated local run and record validation; the only human step is the owner's G4 decision after the milestone.
**Plans**: 13/13 plans complete

Plans:
- [x] 44-01-PLAN.md — tracer: parse one real runner result into a separated observation; decode, backup scan, needs-driver rule, tests
- [x] 44-02-PLAN.md — observation schema, record renderer and validator, mutation battery
- [x] 44-03-PLAN.md — register gates.phase44.trace.unit (one inventory row, Phase 43 ROW_AFTER)
- [x] 44-04-PLAN.md — outcome classes, G4 option taxonomy, options renderer and validator, no-code-change check
- [x] 44-05-PLAN.md — container argument builder, inspect gate, Docker client, name-guarded cleanup, stub
- [x] 44-06-PLAN.md — pinned Dockerfile, decoy-proven save-denial controls, Linux versus host parity
- [x] 44-07-PLAN.md — ROM authorization guard, blocking pre-launch gate, three attempts, observation assembly
- [x] 44-08-PLAN.md — real image build and real decoy controls (no owner file)
- [x] 44-09-PLAN.md — OWNER FILE: blocking gate, then the three attempts
- [x] 44-10-PLAN.md — conditional read-only driver, only if attempt 1 needs it
- [x] 44-11-PLAN.md — cleanup of task Docker resources, finalize, tracked 44-TRACE.md
- [x] 44-12-PLAN.md — tracked 44-G4-OPTIONS.md, docs/verification.md section, docs claim check
- [x] 44-13-PLAN.md — phase gate: unit, CTest, fast command, ci workflow, hygiene, boundary diffs, sign-off

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 42. Libretro Session Instrumentation | 6/6 | Complete    | 2026-12-05 |
| 43. In-Game Profile and Bounded Fix | 9/9 | Complete    | 2026-12-06 |
| 44. Golden Sun Stop Attribution | 13/13 | Complete    | 2026-12-06 |

## Rolling Horizon

Refreshed 2026-12-05 at the v13.0 kickoff; scope detail in the [v13 scope note](../../research/V13.0-MILESTONE-SCOPE.md). Items are recommendations until the owner confirms. Labels: [O] owner decision, [R] recommendation, [U] unknown.

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Immediate (v13.0) | Session instrumentation, in-game profile with one bounded fix, Golden Sun stop attribution (above). [O] | Active. Claims limited to the patched Arkanoid fixture, one host, BIOS-none, and the named trace. No playability, frontend, audio-quality, or hardware claim. |
| Near term | Real-time target and CI cost: hosted-runner variance study, then a speed threshold. [R] | Promote when Phase 42 reports a real-time ratio and Phase 43 either lands a fix or records "no cheap win", and the owner states a real-time requirement. Defer: no hosted variance evidence exists, so a threshold would be unfounded (PROF-04 keeps CI characterization-only). |
| Near term | BIOS-less SWI/HLE (G4) and backup media. [O: deferred] | Promote only after Phase 44 names the first SWI or stop and the owner chooses among the options in its decision note. Defer: the trace may show the stop is not a SWI, or that a save device is needed first. |
| Near term | BIOS-free test-ROM hardware floor (mGBA timer/DMA/IRQ suites, prefetch). [R: next candidate] | Promote if Phase 44 shows BIOS authority is not the next blocker, or the owner prefers rights-clean hardware evidence before BIOS work. Defer: needs rights review for each suite. |
| Mid term | RetroArch homebrew session qualification: host audio, input, pacing, build identity. [R] | Promote after Phase 42 shows the core's real-time ratio and Phase 43 closes. Audible output and playability are a `blocking-human` gate; the owner must be at the frontend boundary. |
| Mid term | License choice and release readiness (NOTICE/provenance audit, release checklist). [R] | Owner gate. Promote when the owner selects a license or a release target. |
| Long term | Bounded retail route (Drill Dozer v9 resume or Golden Sun). [U] | Owner-approved host-enforced save denial (`sandbox-exec` was refused) and a G4 decision. |
| Long term | LibFuturo Player then Playstead reuse, or continue the Libretro route. [R] | A contract gap spec only after a real frontend session exists and persistence is settled. |

### Carried follow-on items from v12.0 (2026-12-05)

Recommendations; none is started. Common bar: a leaf above about 20 percent of sampled time with same-runner repeatability.

| Item | Status | Promote or defer evidence |
|---|---|---|
| Capture-path cost | Superseded in part by Phase 43 | PCM capture costs about 17-20 percent of plain elapsed time; video hash capture is not separable. Promote only if the Phase 43 profile shows capture as a leaf above the bar. |
| Witness driver CPU stop reason (audit W4) | Recommendation, not started | Promote if a BIOS-none regression on the Phase 40 CI gate fails without a cause; Phase 44 may expose a reusable stop-reason path. |
| Oracle verdict in the measurement receipt (audit W5) | Recommendation, not started | Promote when a consumer needs the receipt to carry the verdict; Phase 42 validator already consumes the oracle for the session report. |
