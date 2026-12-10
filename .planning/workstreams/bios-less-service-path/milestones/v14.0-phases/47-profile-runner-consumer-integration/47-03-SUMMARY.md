---
phase: 47-profile-runner-consumer-integration
plan: 03
subsystem: evidence
tags: [hle-evidence, inventory-reconciliation, profile-pins, ctest, hygiene]
requires:
  - plan: 47-01
    provides: the hle.runner.cpuset CI row the evidence manifest reconciles against
provides:
  - contracts/hle-evidence.json (schema gamebloke.hle-evidence/1)
  - hermetic evidence/inventory/pin reconciliation gate
  - gates.hle.evidence.unit in ci and hygiene
affects: [phase-48-local-replay, phase-49-close-out]
actuals:
  tokens: 24000
  tasks: 2
  commits: 2
key-files:
  created:
    - contracts/hle-evidence.json
    - tests/gates/test_hle_evidence.py
  modified:
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt
key-decisions:
  - "The evidence manifest lists the eight HLE check ids public CI must run, including hle.lint."
  - "The gate reconciles forward and reverse against tests/inventory/ci.txt and pins the live agb v16 and agb-hle profile files."
---

# Phase 47 Plan 03: Evidence manifest and inventory gate — Summary

## Outcome

Added `contracts/hle-evidence.json` (schema `gamebloke.hle-evidence/1`) as the
public HLE evidence bookkeeping authority. It lists the eight HLE check ids CI
must run (`cpu.hle`, `cpu.hle.determinism`, `gates.hle.parity.unit`,
`hle.determinism`, `hle.lint`, `hle.runner.cpuset`, `profile.lint.agb-hle`,
`runner.relocation`) and pins the live `profiles/agb.json` at version 16 with
SHA-256
`13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`, and
`profiles/agb-hle.json` at profile_version 1 / contract_version 16 /
`bios_provider: hle:cpuset`.

`tests/gates/test_hle_evidence.py` is a hermetic gate that reconciles the
manifest against `tests/inventory/ci.txt` in both directions (a dropped or
unknown HLE check fails), verifies the pins against the live files, and includes
negative controls for remove/add/change-digest/duplicate/illegal-id/unknown-key.
Registered as `gates.hle.evidence.unit` in ci and hygiene with labels
`gate records unit`, so the hygiene preset's label filter selects it.

## Commits

- `11b49a89` feat(47-03): add HLE evidence manifest and hermetic reconciliation gate
- `eb7671db` feat(47-03): register gates.hle.evidence.unit in ci and hygiene

## Verification

- `ctest --test-dir build/ci -R '^gates\.hle\.evidence\.unit$'` — passed.
- `ctest --test-dir build/hygiene -R '^gates\.hle\.evidence\.unit$'` — passed.
- `profiles/agb.json` byte-identical; no BIOS bytes, BIOS file, or private
  content.

## Deviations

- The executor was terminated by a provider rate limit after both implementation
  tasks were committed and verified, before it could write this SUMMARY or update
  STATE/ROADMAP. The orchestrator reconciled the completed work and closed out
  the plan from the on-disk commits and verified test results; no implementation
  was re-run.
