# Phase 32: Genre-Distinct Homebrew - Pattern Map

**Mapped:** 2026-12-02  
**Files analyzed:** 6  
**Analogs found:** 5 strong / 1 partial

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `.planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json` (new) | config / evidence record | transform | `28-STARTUP-DISPOSITION.md`; `31-RKANOID-RESULT.json` | partial; no existing JSON deferral schema |
| `.planning/workstreams/oss-compatibility-ladder/REQUIREMENTS.md` (update HOME-02 and traceability) | config | transform | same workstream `REQUIREMENTS.md` | exact |
| `.planning/workstreams/oss-compatibility-ladder/ROADMAP.md` (record Phase 32 outcome and progress) | config | transform | same workstream `ROADMAP.md` | exact |
| `.planning/workstreams/oss-compatibility-ladder/STATE.md` (advance phase position and retain decision) | config | transform | same workstream `STATE.md` | exact |
| `.planning/workstreams/oss-compatibility-ladder/state.json` (advance phase status and next action) | config | transform | same workstream `state.json` | exact |
| `.planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-VALIDATION.md` (reuse and complete sign-off) | test | request-response | Phase 31 `31-VALIDATION.md` | strong |

The first five paths are the decision/evidence outputs implied by CONTEXT.md,
RESEARCH.md, and the existing Phase 32 validation contract. `32-VALIDATION.md`
already exists and defines the local evidence check; reuse it rather than
creating another validation document. The intended scope is documentation and
planning state only. Do not add fixture/source files, build integration, or CI
registration.

## Pattern Assignments

### `phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json` (config / evidence record, transform)

**Analog:** `phases/28-drill-dozer-startup-diagnosis/28-STARTUP-DISPOSITION.md`
for explicit disposition, missing observations, and next-action structure;
`phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json` for machine-readable
status and pass accounting.

There is no existing JSON decision record for a fixture deferral. Phase 32's
own validation contract is the schema authority:

**Required record content** (`phases/32-genre-distinct-homebrew/32-VALIDATION.md`, lines 39-52):

```text
The machine-readable decision record must name Solar Guard and Microjam Ghost Capture, their exact blockers, checks excluded by the stop rule, evidence required to reopen them, fixture_passes: 0, and ci_registered: false.

32-HOMEBREW-DECISION.json — phase outcome with exact candidate dispositions, blockers, excluded checks, reopen evidence, zero passes, and no CI registration.
```

Use the existing disposition pattern to keep observations separate from
inferences and specify the next reopening evidence (`28-STARTUP-DISPOSITION.md`,
lines 14-27 and 47-55):

```markdown
| Layer | Status | Reason |
|---|---|---|
| Loader admission or refusal | Missing | Preflight stopped before candidate metadata or loader access. |
| Guest progress and stop reason | Missing | No route process ran, so there are no guest cycles or stop reason. |

## Next action

The owner acts next if the route is to resume: provide exact local content
permission with its source and allowed-use basis, an attempt-specific grant
for the selected RetroArch host, and a host where operating-system-enforced
save denial can be demonstrated.
```

Only copy the separation of status, reason, absent observations, and next
evidence. Those Phase 28 host and authority gates are unrelated to Phase 32.
For JSON structure, Phase 31 puts overall outcome and pass count at the top
(`31-RKANOID-RESULT.json`, lines 1-6):

```json
{
  "schema": "gamebloke.phase31-rkanoid/1",
  "route_status": "smoke-pass",
  "route_passes": 1,
  "admission_status": "passed",
  "blocker": null
}
```

Do not reuse its Phase 31 schema or pass value. Give Phase 32 its own explicit
candidate dispositions and `fixture_passes: 0`; retain `ci_registered: false`.
No source was imported, built, or run, so those fields must describe excluded or
unverified work, not imply runtime observations.

### `REQUIREMENTS.md` (config, transform)

**Analog:** the current workstream requirements file (`REQUIREMENTS.md`).

Preserve HOME-02's conditional contract and mark it complete only when the
decision record names the failed prerequisite/value gates and zero-pass result
(`REQUIREMENTS.md`, lines 32-35). Update its traceability row for Phase 32
(`REQUIREMENTS.md`, lines 80-87):

```markdown
- [ ] **HOME-02**: A second, genre-distinct homebrew route is admitted only if
  its exact packaged assets and source terms, reproducible build, no-save and
  device behavior, and observable result are reviewed. If no candidate passes
  those gates, the route records the concrete blocker and remains deferred.
...
| HOME-02 | Phase 32 | Pending |
```

The requirement allows a concrete documented deferral as its completion path;
completion does not mean a fixture was admitted or passed.

### `ROADMAP.md` (config, transform)

**Analog:** the current workstream roadmap (`ROADMAP.md`).

Use the existing Phase 32 criteria to state the selected deferral and record the
plan count/status in both the phase detail and progress table (`ROADMAP.md`,
lines 49-60 and 88-99):

```markdown
3. If neither eligible route can add meaningful evidence or satisfy its
   prerequisites, the decision records the failed condition for each candidate
   assessed, any check excluded by the stopping rule, and the evidence that
   could reopen the choice. The second route remains deferred with zero fixture
   passes.

**Plans**: TBD
```

Keep the deferral as Phase 32's outcome and leave Phase 33's scope intact; the
roadmap already says a documented deferral can supply the next decision's
input.

### `STATE.md` and `state.json` (config, transform)

**Analogs:** the current workstream state files (`STATE.md`, `state.json`).

`STATE.md` binds current phase, plan, status, and stop point in its frontmatter
and records the phase decision among accumulated context (`STATE.md`, lines
1-19 and 52-69). Its existing policy says refusals/deferrals remain visible
with zero fixture passes (`STATE.md`, lines 56-60). After Phase 32 is complete,
advance the current position to the next workstream phase and retain concise
candidate blockers, exclusions, reopening evidence, and the zero-pass result.

`state.json` records phase status and a single next action (`state.json`, lines
5-32):

```json
{
  "number": "32",
  "name": "Genre-Distinct Homebrew",
  "status": "pending"
}
...
"next": {
  "command": "$gsd-progress --next",
  "label": "Advance to the next step (plan phase 32)",
  "reason": "Phase 2 of 4 — needs a plan"
}
```

On phase completion, update only the corresponding phase status and normal GSD
next-phase metadata. Do not leave state reporting Phase 32 as pending after the
roadmap and requirements record its completed deferral.

### `32-VALIDATION.md` (test, request-response)

**Analog:** `phases/31-modern-rkanoid-route/31-VALIDATION.md`.

Reuse Phase 32's already written targeted verification contract. It calls for
checking candidate names, blocker/exclusion/reopen fields, zero passes, and no
CI registration, and separately checks that the fixture manifest and ARM
inventory remain unchanged (`32-VALIDATION.md`, lines 37-52):

```markdown
| 32-01-01 | 01 | 1 | HOME-02 | T-32-01 | Unadmitted source or assets are not materialized, built, or run; the record explicitly preserves zero passes | Local evidence-contract check | `python3 -I -c '<assert exact candidate IDs, deferred dispositions, non-empty blockers/excluded checks/reopen evidence, fixture_passes == 0, and ci_registered is false in 32-HOMEBREW-DECISION.json>'` | ❌ Wave 0 | ⬜ pending |
| 32-01-02 | 01 | 1 | HOME-02 | T-32-01 | No candidate is silently promoted into recurring CI | Manifest and ARM inventory diff check | `git diff --exit-code -- tests/fixtures/manifest.json tests/inventory/diagnostics-arm.txt` | ✅ | ⬜ pending |
```

The prior phase's validation file separates focused checks, full workflow cost,
and receipt verification (`31-VALIDATION.md`, lines 37-43 and 66). Phase 32's
validation contract explicitly says this deferral needs no game run, rights
opinion, or RetroArch check (`32-VALIDATION.md`, lines 56-58). Do not register a
new CTest target or CI lane for the documentation check.

## Shared Patterns

### Fail-closed candidate accounting

**Sources:** `32-VALIDATION.md` lines 39-52; `28-STARTUP-DISPOSITION.md` lines
14-27. For each assessed candidate, record its disposition, concrete blocker,
checks excluded by the stop rule, and evidence required to reopen. Keep missing
observations explicit; report `fixture_passes: 0` and `ci_registered: false`.

### Keep planning status consistent

**Sources:** workstream `REQUIREMENTS.md` lines 80-87, `ROADMAP.md` lines 88-99,
`STATE.md` lines 1-19, and `state.json` lines 5-32. Update the requirement,
phase checklist/progress, human-readable state, and machine-readable state from
the same verified decision-record outcome.

### No fixture or CI promotion during deferral

**Source:** `32-VALIDATION.md` lines 41-52. Preserve `tests/fixtures/manifest.json`
and `tests/inventory/diagnostics-arm.txt`; the local record check is one-off and
does not justify a recurring test lane. Do not introduce source import, build,
game execution, or fixture files under this deferral.

## No Exact Analog Found

| File | Reason |
|------|--------|
| `phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json` | The repository has a machine-readable successful route receipt (`31-RKANOID-RESULT.json`) and a narrative pre-launch disposition (`28-STARTUP-DISPOSITION.md`), but no machine-readable candidate deferral record. Use Phase 32's existing validation contract as the required field list and create only the named evidence artifact. |

## Metadata

**Analog search scope:** Phase 32 artifacts, the preceding Phase 31 workstream
artifacts, and the Phase 28 startup-disposition record.  
**Tracked-source gate:** Every named existing analog was verified with
`git ls-files`; all are tracked.  
**Pattern extraction date:** 2026-12-02
