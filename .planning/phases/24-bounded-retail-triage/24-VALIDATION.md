---
phase: "24"
slug: "bounded-retail-triage"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-11-26"
---

# Phase 24 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Existing CTest/CMake gates, shell orchestration, and Python record checks |
| **Config file** | `CMakeLists.txt` and the phase-local verification command to be planned |
| **Quick run command** | `scripts/check-phase24-retail-triage.sh` (Wave 0 must create it) |
| **Full suite command** | `cmake --workflow --preset ci` plus `scripts/check-phase24-retail-triage.sh` |
| **Estimated runtime** | Not measured yet; record actual phase-check critical path after the first successful run |

---

## Sampling Rate

- **After every task commit:** Run the focused phase command once it exists; before Wave 0, run the relevant deterministic source/record checks named in the plan.
- **After every plan wave:** Run `scripts/check-phase24-retail-triage.sh`; do not use owner retail content in CI.
- **Before `$gsd-verify-work`:** Run the full canonical workflow and the phase-local check, with probes limited to the owner-approved local scope.
- **Max feedback latency:** Measure in Wave 0; the metadata and refusal controls must stay ahead of guest execution.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 24-01-01 | 24-01 | 1 | FIX-02 | — | Missing or changed private inputs refuse before guest execution; identifying artifacts remain ignored | local integration | MISSING — Wave 0 creates `scripts/check-phase24-retail-triage.sh` | ❌ W0 | ⬜ pending |
| 24-01-02 | 24-01 | 1 | PLAY-05 | — | Fresh bounded Mario Kart probe and conditional WarioWare route use the declared build, input, and profile | local guest | MISSING — Wave 0 adds deterministic probe and route evidence to the phase command | ❌ W0 | ⬜ pending |
| 24-02-01 | 24-02 | 1 | PLAY-04 | — | Independent fresh Hamtaro probe records nearest confirmed checkpoint or first blocker with a bounded outcome | local guest | MISSING — Wave 0 adds Hamtaro evidence to the phase command | ❌ W0 | ⬜ pending |

*Task IDs and commands are a planning seed; the planner must align this map with the final plan files and keep every requirement covered.*

---

## Wave 0 Requirements

- [ ] `scripts/check-phase24-retail-triage.sh` — bounded local preflight/probe orchestration with missing/changed-input negative controls
- [ ] Private receipt/result validation — source permission, exact build/input/profile binding, and ignored-storage checks

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Named scene interpretation when no machine-readable semantic checkpoint exists | PLAY-04, PLAY-05 | The current runner exposes machine output but no retail-scene oracle; bytes or a generic PASS cannot identify the game scene | Review only the private captured evidence against the documented checkpoint; keep the observation separate from automated runner status. This is not subjective playability acceptance. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency measured and kept within the project’s useful local-check target
- [ ] `nyquist_compliant: true` set in frontmatter after successful validation

**Approval:** pending
