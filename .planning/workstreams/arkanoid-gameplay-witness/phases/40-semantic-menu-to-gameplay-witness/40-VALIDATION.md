---
phase: "40"
slug: "semantic-menu-to-gameplay-witness"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-05"
---

# Phase 40 - Validation Strategy

> Source: 40-RESEARCH.md Validation Architecture and 40-CONTEXT.md D-01..D-06.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest; C driver linked to `gamebloke_core`; CMake gate script; Python unit tests under the Phase 39 `gates.*` wiring where Python is used |
| **Config file** | `tests/diagnostics.cmake` (arm block, admitted + Release), `tests/inventory/diagnostics-arm.txt` |
| **Quick run command** | the new witness-controls test (canned transcripts, no network): `ctest --test-dir build/diagnostics-arm -R homebrew.rkanoid.witness-controls` |
| **Full suite command** | `cmake --workflow --preset ci`, plus the diagnostics-arm workflow (needs locked toolchain and network) |
| **Estimated runtime** | witness about 10 s local (est.), controls about 0.1 s |

## Per-Requirement Verification

| Req | Behavior | Test | Automated |
|-----|----------|------|-----------|
| WIT-01 | oracle derived from pinned source; both IWRAM witnesses flip MENU to IN_GAME | `homebrew.rkanoid.witness` | yes |
| WIT-02 | timed START schedule reaches IN_GAME by the epoch bound with a VALID frame | `homebrew.rkanoid.witness` | yes |
| WIT-03 | no-input and wrong-input controls stay MENU; fresh replay equal on verdict, transition cycle, RAM bytes, frame digest | witness + witness-controls | yes |

## Negative Controls (must fail the gate)

wrong witness address or expected value; press shorter than a frame or wrong bit; bound one frame short of the transition; one corrupted replay input byte or image; missing toolchain gives a visible `locked-toolchain-missing` FAIL.

## Sampling Rate

After each task: witness-controls quick run. Before the PR: full local `cmake --workflow --preset ci`, the diagnostics-arm run for the witness, and a configure-only proof-stage inventory check.

**Approval:** pending
