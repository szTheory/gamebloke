---
phase: "41"
slug: "in-game-measurement-and-stop-reason-triage"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-05"
---

# Phase 41 - Validation Strategy

> Source: 41-RESEARCH.md Validation Architecture and 41-CONTEXT.md D-01..D-06.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Python `unittest` driven by CTest (`gates.*` wiring from Phase 39); a stub driver for stop and refusal paths; a real-driver local run |
| **Config file** | `tests/ci_gates.cmake`, `tests/inventory/ci.txt` (one new sorted row per registered test), `tests/diagnostics.cmake` (driver target only) |
| **Quick run command** | `cd tests/gates && python3 -B -m unittest test_phase41_measure` |
| **Full suite command** | `cmake --workflow --preset ci` plus the exact lane command `python3 -B tests/gates/phase37_arm.py lane --receipt build/phase37-arm/arm-lane.json` |
| **Estimated runtime** | unit about 1 s; real local measurement about 45 s (24 launches) |

## Per-Requirement Verification

| Req | Behavior | Test | Automated |
|-----|----------|------|-----------|
| WIT-04 | every stop/refusal on the path recorded with cause; SWI/IRQ/BIOS-none exits 3 with OWNER-DECISION.md | stub-driver unit tests, header-drift test, `control-stop` against the generated SWI fixture (local) | yes |
| MEAS-01 | ABBA matched pairs, spread, guest-work equality (cycles, instructions, frame sha, RAM sha), capture separation | unit tests + local real run | yes |
| MEAS-02 | receipt states ceiling, `validate` rejects ceiling-claim, stale, schema and path-escape receipts; follow-on perf recorded not started | `validate` negatives; docs/SUMMARY check | yes |

## Negative Controls (must fail)

guest-output mismatch (single-field mutations); wrong schema; stale digest or driver; ceiling claim set true; open owner decision; path escape; duplicate keys; missing `private/` gives `private-evidence-missing` (exit 2); a stop table that is silently empty when a stop was recorded.

**Approval:** pending
