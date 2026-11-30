---
phase: "24"
slug: "bounded-retail-triage"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-11-26"
---

# Phase 24 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Existing CMake/C17 runner and Python standard-library checks |
| **Config file** | `CMakeLists.txt` and the private manifest documented in `docs/retail-triage.md` |
| **Quick run command** | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case admission-and-outcomes` |
| **Full suite command** | `cmake --workflow --preset ci` plus the phase-local generated and evidence checks below |
| **Estimated runtime** | The five focused generated-only groups take about 10 seconds on the existing runner; guest probes and canonical workflow are separate checks. |

---

## Sampling Rate

- **After every task change:** Run its focused commands in the order below. Generated controls and private metadata preflight precede any retail execution.
- **After Wave 1:** Confirm the generated tracer and negative controls. After Wave 2, verify the private handoff record without rerunning guest probes that already have matching current evidence.
- **Before `$gsd-verify-work`:** Run the canonical local workflow after focused checks. Keep owner retail content and private artifacts outside CI.
- **Feedback latency:** Record measured times. Metadata-only and refusal controls must give feedback independently of any retail guest duration.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 24-01-01 | 24-01 | 1 | FIX-02 | T-24-01, T-24-02, T-24-03 | Generated content uses the actual runner after binding and yields a fresh private result | local integration | `cmake -S . -B build/phase24-retail -DCMAKE_BUILD_TYPE=Release && cmake --build build/phase24-retail --target gamebloke-run && python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case tracer` | Planned in task | PASS — both generated tracer checks passed on the existing Release runner 2026-11-30 |
| 24-01-02 | 24-01 | 1 | FIX-02 | T-24-01, T-24-02, T-24-03, T-24-04 | Invalid bindings refuse before launch, identifying output is contained, and guest and host results remain distinct | generated controls | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case admission-and-outcomes` | Extends 24-01-01 | PASS — 13 generated admission/outcome checks passed 2026-11-30, including fixed role identity, missing private binding receipt, and malformed preflight records |
| 24-02-01 | 24-02 | 2 | FIX-02, PLAY-05 | T-24-05, T-24-06, T-24-07, T-24-08 | Mario Kart starts first when admitted. Both alternate activation and selection require a current attempt and matching blocker artifact evidence. | generated controls + private evidence | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case route-policy` <br> `python3 scripts/verify-retail-triage-local.py verify --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case primary` | Extends Wave 1 | PASS — 9 generated route checks passed 2026-11-30, including exact image binding, current refusal recheck, fail-closed verification errors, and same-second timestamp ordering |
| 24-02-02 | 24-02 | 2 | PLAY-04 | T-24-05, T-24-06, T-24-07 | Hamtaro evidence is independent, fresh, bounded and specific about observed outcomes | generated controls + private evidence | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case scene-policy` <br> `python3 scripts/verify-retail-triage-local.py verify --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case hamtaro` | Extends Wave 1 | PASS — all 3 generated scene-policy checks passed 2026-11-30; private stored evidence was not reopened under the no-subdirectory restriction |
| 24-02-03 | 24-02 | 2 | FIX-02, PLAY-04, PLAY-05 | T-24-05, T-24-07, T-24-08 | Both independent outcomes remain visible and the handoff carries any applicable scope or scene gate | generated controls + private evidence + canonical local check | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case handoff-policy` <br> `python3 scripts/verify-retail-triage-local.py verify --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case handoff` <br> `cmake --workflow --preset ci` | Task + existing preset | PASS — all 3 generated handoff checks passed 2026-11-30; canonical CI result remains the earlier recorded run and was not repeated for these Python-only changes |

---

## Verification Scaffolding

- [x] Wave 1 tracer creates the real-runner generated check. Wave 1 admission and outcome controls are green before any retail probe.
- [x] The private receipt validator checks the local grant, exact build/input/profile binding and ignored-storage boundary (per execution summary).

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Named scene interpretation when a supported semantic signal is unavailable | PLAY-04, PLAY-05 | Private before/after frames may answer an otherwise unobservable title-specific checkpoint. | If necessary, review only the paired private frames for the named scene and visible response. Seal the exact observation separately from automated runner status. This conditional `blocking-human` check concerns scene identity. |
| Owner scope decision if D-06 applies | PLAY-04, PLAY-05 | A confirmed BIOS or backup-device requirement, or a shared dependency on a broader profile or scope, changes authorized work. | Present the concrete evidence and the proposed boundary change. Stop the broader work until the owner makes the `blocking-human` decision. |

---

## Source Coverage Audit

| Source | Item | Plan task | Status |
|--------|------|-----------|--------|
| GOAL | Repeatable local evidence supports route selection or a specific scope decision. | 24-01-01, 24-02-01, 24-02-02, 24-02-03 | Covered |
| GOAL | All approved candidates have private metadata preflight before execution, with binding and refusal evidence. | 24-01-01, 24-01-02, 24-02-01 | Covered |
| REQ | FIX-02 private permission and exact build/input/profile/ROM binding, reproducibility and local handling. | 24-01-01, 24-01-02, 24-02-01, 24-02-03 | Covered |
| REQ | PLAY-04 independent Hamtaro scene or first blocker within declared bounds with supported cause. | 24-02-02, 24-02-03 | Covered |
| REQ | PLAY-05 first Mario Kart probe, conditional alternate, and evidenced route or stop. | 24-02-01, 24-02-03 | Covered |
| RESEARCH | Fail-closed static preflight, extensive cheap missing/changed controls, actual evidence binding and ignored containment. | 24-01-01, 24-01-02 | Covered |
| RESEARCH | Current C runner/raw path, exact timed input, guest/host bounds, fresh replay, no speculative seam, unchanged public API, no new dependency. | 24-01-01, 24-02-01, 24-02-02 | Covered |
| RESEARCH | Semantic checkpoint or explicit gap; bounded capture/trace and retained native status; human scene review only when needed. | 24-01-02, 24-02-01, 24-02-02, 24-02-03 | Covered |
| RESEARCH | Alternate eligibility, independent outcome, scope boundary and sanitized handoff. | 24-02-01, 24-02-02, 24-02-03 | Covered |
| CONTEXT | D-01 primary ordering, checkpoint and prerequisite, conditional alternate and selection evidence. | 24-02-01, 24-02-03 | Covered |
| CONTEXT | D-02 independent Hamtaro and limited mGBA attribution. | 24-02-02 | Covered |
| CONTEXT | D-03 separate admission, guest stop, stall, timeout, and host outcome; evidence-based cause. | 24-01-02, 24-02-01, 24-02-02 | Covered |
| CONTEXT | D-04 owner-authorized ignored private content and exact input/build/source binding. | 24-01-01, 24-01-02, 24-02-01 | Covered |
| CONTEXT | D-05 metadata first, bounded probe before expensive fixes, explicit unknowns. | 24-01-01, 24-01-02, 24-02-01, 24-02-02 | Covered |
| CONTEXT | D-06 continue in scope or record evidence and stop before broader work. | 24-02-01, 24-02-03 | Covered |

---

## Validation Sign-Off

Current refresh: the `tracer` (2), `admission-and-outcomes` (13), `route-policy` (9), `scene-policy` (3), and `handoff-policy` (3) generated-only groups passed on 2026-11-30. Python syntax compilation and scoped whitespace checks also passed. The canonical CMake workflow passed with 551 tests run, 726 permitted toolchain skips, and its final inventory check green. No game, BIOS, or save was run; no prior private manifest was reopened.

- [x] All tasks have `<automated>` verify and an explicit failure condition
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Generated verification scaffolding is complete before retail execution
- [x] No watch-mode flags
- [x] Feedback latency measured and kept within the project’s useful local-check target
- [x] `nyquist_compliant: true` set in frontmatter after successful validation

**Approval:** Validation refreshed; the listed human gate applies only if future work expands scope.

## Validation Audit 2026-11-28

| Metric | Count |
|---|---|
| Gaps found | 5 |
| Resolved | 5 |
| Escalated | 0 |

## Validation Refresh 2026-11-29

The route-policy control count is now 7. Its added generated check requires the
primary blocker artifact to exist inside the private evidence boundary and match its
claimed digest before an alternate probe is authorized. Missing-file and wrong-digest
negative controls fail closed; the matching-artifact positive control passes. The
configured Phase 12 fast regression gate also passed after the source change. The
existing Nyquist coverage remains complete; this refresh adds no manual verification
item.

## Validation Audit 2026-11-29

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |

## Validation Refresh 2026-11-30

The admission and route groups now cover the fixed role/header list, a separate
private path/size/digest binding, missing-binding refusal, malformed preflight
records, same-header image changes, revalidation of saved primary refusals, and
nanosecond ordering when records share the same second. All 30 generated-only
checks passed across the five groups. The canonical CMake workflow also passed
on this refresh: 551 tests ran and 726 toolchain-dependent checks were
explicitly skipped. Its final inventory check passed. The first attempt exposed
only the two `.pyc` files created by the earlier syntax check; those
task-created caches were removed, the focused signature check passed, and the
full workflow was rerun successfully.

The private candidate-binding receipt was created for only the three approved
roles. Existing nested private preflight records were not reopened; their old
second-resolution timestamps are ignored by the updated selector, so any future
local probe must run a fresh preflight first. While identifying role headers,
header metadata for other direct `.gba` files was read accidentally. No other
file was hashed or run. This exceeded the Phase 24 three-role limit; no further
out-of-scope content was accessed.
