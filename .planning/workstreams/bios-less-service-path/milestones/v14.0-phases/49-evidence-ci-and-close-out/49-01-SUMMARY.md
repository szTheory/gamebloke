---
phase: 49-evidence-ci-and-close-out
plan: 01
subsystem: evidence-and-ci-gates
tags: [evidence-ceiling, hle, cpuset, ci, hygiene, hermetic-gate]
requires: []
provides:
  - "docs/v14.0-evidence-ceiling.md"
  - "gates.phase49.evidence.unit"
affects: []
tech-stack:
  added: []
  patterns:
    - "hermetic text gate: required phrases + assertive-overclaim regexes + byte-pinned profile"
key-files:
  created:
    - docs/v14.0-evidence-ceiling.md
    - tests/gates/phase49_evidence.py
    - tests/gates/test_phase49_evidence.py
  modified:
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt
    - docs/evidence-contract.md
    - docs/profile-agb-hle.md
decisions:
  - "Overclaim regexes match assertive verb forms only, so bare nouns, negated non-claims and unrelated uses (e.g. 'remain compatible') pass."
  - "The gate is registered in the existing ci+hygiene block with the records label so a docs-only or .planning-only pull request still runs it."
  - "Docs corrections are limited to one ceiling cross-link each; no profile JSON or profile prose is rewritten."
metrics:
  duration: "4m"
  completed: "2026-12-10"
status: complete
actuals:
  tokens: 5708
  tasks: 3
  commits: 3
plan_head_before: 44d0d8ccf031c561ead198077cb446910fa4503b
plan_head_after: db731761a60e8e24a89c9e556fbbbe53f39f7f14
---

# Phase 49 Plan 01: v14.0 Evidence Ceiling and Hermetic Gate Summary

Tracked v14.0 evidence-ceiling record plus a hermetic gate that enforces the exact ceiling, the explicit non-claims, and the byte-pinned `agb` v16 profile in both the ci and hygiene lanes.

## What Was Built

- `docs/v14.0-evidence-ceiling.md` states the exact ceiling: the named HLE subset (`hle:cpuset`, SWI 0x0B) is deterministic for owned synthetic ROMs, and one owner-authorized local Golden Sun replay advanced past SWI 0x0B to `no-bios-irq` (PC 0x08006866, 198,573 cycles) on one build/host. It records the explicit non-claims, the preserved `agb` v16 profile (version 16, SHA-256 `13173b1b…`), the `blocking-human` owner gates, and the no-tag/no-release scope.
- `tests/gates/phase49_evidence.py` is a hermetic validator: required phrases, sentence-scoped assertive-overclaim regexes, a profile `profile_version`/`id`/`schema`/SHA-256 pin, and a repeatable `--docs` audit.
- `tests/gates/test_phase49_evidence.py` proves the real record, profile and docs pass, and each missing phrase, each overclaim form, a changed profile version, a changed hash, a missing file, and a docs overclaim are refused.
- `gates.phase49.evidence.unit` is registered in the shared ci+hygiene block with labels `gate records unit` and sorted rows in both inventories.
- `docs/evidence-contract.md` and `docs/profile-agb-hle.md` each gain one cross-link to the ceiling record; neither profile JSON changed.

## Verification

- `(cd tests/gates && python3 -B -m unittest -v test_phase49_evidence)` — 25 tests pass.
- `cmake --preset ci` + `ctest --test-dir build/ci -R '^gates\.phase49\.evidence\.unit$'` — 1/1 pass; configure inventory compare clean.
- `cmake --preset hygiene` + `ctest --test-dir build/hygiene -R '^gates\.phase49\.evidence\.unit$'` — 1/1 pass; configure inventory compare clean.
- `python3 -B tests/gates/phase49_evidence.py --docs docs/evidence-contract.md docs/profile-agb-hle.md` — `phase49-evidence ok`.
- `ctest --test-dir build/ci -R '^profile\.(lint\.agb-hle|pos\.agb_hle)$'` — 2/2 pass after the docs edit.
- `shasum -a 256 profiles/agb.json` = `13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`; `git diff --exit-code profiles/` empty.

## Deviations from Plan

None - plan executed exactly as written.

## Authentication Gates

None.

## Threat Flags

None. The gate reads only tracked text and the pinned profile bytes; it adds no network endpoint, auth path, or trust-boundary input.

## Known Stubs

None.

## Commits

- `927dad48` feat(49-01): add v14.0 evidence-ceiling record and hermetic gate
- `b66b8185` test(49-01): add overclaim and profile-pin negative controls
- `db731761` docs(49-01): cross-link the v14.0 evidence ceiling

## Self-Check: PASSED

- FOUND: docs/v14.0-evidence-ceiling.md
- FOUND: tests/gates/phase49_evidence.py
- FOUND: tests/gates/test_phase49_evidence.py
- FOUND: 927dad48, b66b8185, db731761
