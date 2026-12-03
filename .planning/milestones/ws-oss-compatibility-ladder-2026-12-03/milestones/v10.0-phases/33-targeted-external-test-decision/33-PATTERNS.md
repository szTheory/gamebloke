# Phase 33: Targeted External Test Decision - Pattern Map

**Mapped:** 2026-12-02  
**Files analyzed:** 8  
**Analogs found:** 8 / 8

## Scope

The recommended Phase 33 outcome is a documentary no-case decision. Use the current coverage inventory, Phase 31 evidence, and the exact candidate findings in `33-RESEARCH.md`. Preserve the BIOS-none / save-none profile and record zero new fixture passes with no CI registration. Do not add a candidate ROM, source import, fixture, CMake/CTest entry, CI change, or implementation change. Candidate materialization, build, and guest execution are outside the recommended path.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `33-EXTERNAL-TEST-DECISION.json` (new; proposed name) | config / evidence record | transform | `phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json` | strong; same documented no-case/zero-pass outcome |
| `33-VALIDATION.md` (new) | test | transform | `phases/32-genre-distinct-homebrew/32-VALIDATION.md` | exact workflow shape |
| `33-01-SUMMARY.md` (new) | utility / handoff record | transform | `phases/32-genre-distinct-homebrew/32-01-SUMMARY.md` | exact |
| `33-VERIFICATION.md` (new) | utility / verification report | transform | `phases/32-genre-distinct-homebrew/32-VERIFICATION.md` | exact |
| `REQUIREMENTS.md` (update OSS-01 status/traceability) | config | transform | workstream `REQUIREMENTS.md` | exact |
| `ROADMAP.md` (record outcome and progress) | config | transform | workstream `ROADMAP.md` | exact |
| `STATE.md` (advance phase position after verification) | config | transform | workstream `STATE.md` | exact |
| `state.json` (machine-readable phase status/next action) | config | transform | workstream `state.json` | exact |

The decision-record filename is a planning suggestion; use the name selected in the Phase 33 plan consistently across validation, summary, roadmap, and verification references. `33-RESEARCH.md` is the upstream evidence source and already exists; do not rewrite it unless the plan specifically requires recording the outcome there.

## Pattern Assignments

### `33-EXTERNAL-TEST-DECISION.json` (config / evidence record, transform)

**Analog:** `phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json` (lines 1-31, 32-67, 79-114). Reuse its explicit disposition, profile, absent observations, unmeasured costs, stop boundary, and reopening-evidence structure. Phase 31's `31-RKANOID-RESULT.json` (lines 65-90) is a secondary source for keeping profile, semantic status, raw output, and evidence ceiling as distinct fields.

```json
{
  "disposition": "deferred",
  "fixture_passes": 0,
  "ci_registered": false,
  "checkpoint_status": "unverified",
  "intended_profile": {
    "machine": "agb",
    "boot": "direct-start",
    "bios": "none",
    "cart": "rom-only",
    "version": 16,
    "save": "none",
    "peripherals": "none"
  },
  "observations": { "guest": null, "input": null, "video": null, "audio": null },
  "timings_seconds": { "setup": null, "build": null, "route": null, "workflow": null }
}
```

Record each considered case's exact named behavior and the existing tests/evidence it overlaps, then its disposition, blocking admission/result facts, excluded checks, and evidence that could reopen it. Preserve unknowns as unknown; do not turn source-level hypotheses into guest observations or estimate candidate costs from Phase 31 measurements. The Phase 33 research recommends no case because the candidate leads either overlap existing named checks, violate the BIOS-none boundary, or lack a source-grounded semantic result, negative control, pinned build/startup path, or complete output/rights review (`33-RESEARCH.md`, lines 49-53, 79-90, 217-228).

### `33-VALIDATION.md` (test, transform)

**Analog:** `phases/32-genre-distinct-homebrew/32-VALIDATION.md` (lines 16-24, 37-58, 62-75).

```markdown
The machine-readable decision record must name each assessed case, its exact
overlap or admission blocker, excluded checks, and reopening evidence. Record
fixture_passes: 0 and ci_registered: false. This is a one-off local check, not
a new recurring CI lane.
```

Use a focused decision-record/schema check and scoped diff checks to establish that the result is complete and no candidate fixture, import, CMake/CTest registration, CI workflow, inventory entry, or implementation file changed. The research lists `git diff --check` and unchanged registration scope as the quick check (`33-RESEARCH.md`, lines 243-268). A full emulator workflow is not needed for a documentation-only no-case result. Keep the human judgment limited to whether source evidence establishes a distinct named gap; rights, profile, or expected-result uncertainty is recorded as a deferral, not resolved by a local check.

### `33-01-SUMMARY.md` (utility / handoff record, transform)

**Analog:** `phases/32-genre-distinct-homebrew/32-01-SUMMARY.md` (lines 28-71, 91-116, 126-136).

```yaml
key-files:
  created:
    - phases/33-targeted-external-test-decision/33-EXTERNAL-TEST-DECISION.json
    - phases/33-targeted-external-test-decision/33-01-SUMMARY.md
  modified:
    - phases/33-targeted-external-test-decision/33-VALIDATION.md
    - REQUIREMENTS.md
    - ROADMAP.md
    - STATE.md
    - state.json
key-decisions:
  - "Record the no-case outcome from the named evidence comparison."
  - "Keep fixture passes at zero and add no CI registration."
```

Summarize which candidate route was considered, why it does not qualify, the evidence and validation performed, and the explicit no-materialization/no-run boundary. State that candidate costs remain unmeasured. Update the Phase 34 handoff only after Phase 33 verification; keep the summary's file list and decision consistent with the actual plan.

### `33-VERIFICATION.md` (utility / verification report, transform)

**Analog:** `phases/32-genre-distinct-homebrew/32-VERIFICATION.md` (lines 55-109, 115-121).

```markdown
| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | The decision names the uncovered behavior or establishes that no gap warrants a case. | VERIFIED | Decision record is consistent with the current inventory and Phase 31/32 evidence. |
| 2 | A ruled-out or unqualified case remains at zero passes and is not registered. | VERIFIED | Decision record reports zero passes; fixture, build, CMake/CTest, CI, and inventory scope is unchanged. |
```

Verify the decision against the research and named in-repository evidence, then check the OSS-01 handoff across the decision record, requirements traceability, roadmap, human-readable state, and machine-readable state. Explicitly report that no candidate was materialized, built, or run. Do not claim a guest result, candidate cost, hardware oracle, rights clearance, or compatibility result.

### Workstream bookkeeping: `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `state.json`

**Analogs:** the corresponding files in `.planning/workstreams/oss-compatibility-ladder/` (tracked same-file patterns). Phase 32's handoff shows the fields that move together: `32-01-SUMMARY.md` lines 35-54; `32-VERIFICATION.md` lines 61-62 and 79-95.

```text
REQUIREMENTS.md: change OSS-01 from Pending only when the verified no-case branch satisfies it.
ROADMAP.md: record the no-case outcome, zero new registrations, and Phase 34 as next.
STATE.md: identify Phase 33 complete and Phase 34 as the current/next phase after verification.
state.json: mirror the verified phase statuses and next action.
```

Keep the human and machine state aligned. Phase 32's summary lists the synchronized files (`32-01-SUMMARY.md`, lines 35-45); its verifier checks the corresponding outcome and next-phase values across `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, and `state.json` (`32-VERIFICATION.md`, lines 61-62, 81-85). Use the normal OpenGSD bookkeeping update rather than hand-maintaining derived state in isolation.

## Shared Patterns

### Candidate evidence and pass accounting

**Sources:** `32-HOMEBREW-DECISION.json` lines 18-31 and candidate sections; `31-RKANOID-RESULT.json` lines 65-90; `docs/evidence-contract.md` as identified in `33-CONTEXT.md` lines 45-53. Keep source claims, observed guest progress, raw bytes, and frontend presentation distinct. No candidate run means guest/input/video/audio observations and candidate timings are null or explicitly unmeasured. Refusal, deferral, missing result, or a route stopped before its expected result means zero fixture passes.

### Fail-closed scope

**Sources:** `33-CONTEXT.md` lines 21-29; `32-VALIDATION.md` lines 44-58. Keep BIOS-none, save-none, no-peripheral `agb` v16. Unknown startup/SWI, save/device, output-rights, header/logo, expected-result provenance, or negative-control behavior stays a blocker. A digest proves identity only. Do not import/build/run a candidate to fill a gap that has not cleared admission.

### Documentary verification and handoff

**Sources:** `33-RESEARCH.md` lines 243-268; `32-01-SUMMARY.md` lines 91-116; `32-VERIFICATION.md` lines 75-109. Validate the record and unchanged fixture/CI scope, then synchronize requirement, roadmap, state, and summary from the verified outcome. No owner UAT or emulator regression workflow is needed for an objectively checked documentary no-case result.

## No Analog Found

None. Phase 32 is a close documented-deferral analog, and its machine-readable state, validation, summary, verification, and workstream handoff patterns all match Phase 33's recommended documentation-only result.

## Metadata

**Analog search scope:** Phase 31 and 32 artifacts, current Phase 33 context/research, and the OSS compatibility workstream's requirements, roadmap, state and machine-readable state.  
**Tracked-source gate:** All named analogs were checked with `git ls-files --`; every analog path is tracked.  
**Pattern extraction date:** 2026-12-02
