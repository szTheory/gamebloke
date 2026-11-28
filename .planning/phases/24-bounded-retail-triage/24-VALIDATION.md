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
| **Estimated runtime** | Measure the targeted build, generated controls, guest probes and canonical workflow separately at execution. |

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
| 24-01-01 | 24-01 | 1 | FIX-02 | T-24-01, T-24-02, T-24-03 | Generated content uses the actual runner after binding and yields a fresh private result | local integration | `cmake -S . -B build/phase24-retail -DCMAKE_BUILD_TYPE=Release && cmake --build build/phase24-retail --target gamebloke-run && python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case tracer` | Planned in task | PASS — runner rebuilt and tracer control passed 2026-11-28 |
| 24-01-02 | 24-01 | 1 | FIX-02 | T-24-01, T-24-02, T-24-03, T-24-04 | Invalid bindings refuse before launch, identifying output is contained, and guest and host results remain distinct | generated controls | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case admission-and-outcomes` | Extends 24-01-01 | PASS — admission/outcome controls passed 2026-11-28 |
| 24-02-01 | 24-02 | 2 | FIX-02, PLAY-05 | T-24-05, T-24-06, T-24-07, T-24-08 | Mario Kart starts first when admitted. Both alternate activation and selection require evidence. | generated controls + private evidence | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case route-policy` <br> `python3 scripts/verify-retail-triage-local.py verify --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case primary` | Extends Wave 1 | PASS — route control passed; stored receipt check retained from plan summary (private manifest unavailable for this audit) |
| 24-02-02 | 24-02 | 2 | PLAY-04 | T-24-05, T-24-06, T-24-07 | Hamtaro evidence is independent, fresh, bounded and specific about observed outcomes | generated controls + private evidence | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case scene-policy` <br> `python3 scripts/verify-retail-triage-local.py verify --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case hamtaro` | Extends Wave 1 | PASS — scene control passed; stored receipt check retained from plan summary (private manifest unavailable for this audit) |
| 24-02-03 | 24-02 | 2 | FIX-02, PLAY-04, PLAY-05 | T-24-05, T-24-07, T-24-08 | Both independent outcomes remain visible and the handoff carries any applicable scope or scene gate | generated controls + private evidence + canonical local check | `python3 tests/retail_triage_local_test.py --runner build/phase24-retail/gamebloke-run --case handoff-policy` <br> `python3 scripts/verify-retail-triage-local.py verify --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case handoff` <br> `cmake --workflow --preset ci` | Task + existing preset | PASS — handoff control and canonical CI passed; stored receipt check retained from plan summary (private manifest unavailable for this audit) |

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

Current audit: the runner tracer, admission/outcome, route, scene, and handoff generated controls passed. The canonical `cmake --workflow --preset ci` run passed with 551 tests executed and 726 permitted toolchain skips. Private receipt checks remain evidenced by the Phase 24 execution summary; the manifest was unavailable in this process, so this audit did not open private game data or launch a guest.

- [x] All tasks have `<automated>` verify and an explicit failure condition
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Generated verification scaffolding is complete before retail execution
- [x] No watch-mode flags
- [x] Feedback latency measured and kept within the project’s useful local-check target
- [x] `nyquist_compliant: true` set in frontmatter after successful validation

**Approval:** pending

## Validation Audit 2026-11-28

| Metric | Count |
|---|---|
| Gaps found | 5 |
| Resolved | 5 |
| Escalated | 0 |
