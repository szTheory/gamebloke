# Phase 39: Gate Hardening - Context

**Gathered:** 2026-12-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Later gate scripts land inside CI, and gate evidence behaves predictably on a fresh clone. Delivers GATE-01 (Python gate unit tests under CTest and in the CI inventory), GATE-02 (a `validate` subcommand per consumed receipt kind: fast, lane, measure-cost, with negative controls), and GATE-03 (a documented, tested "local-only evidence missing" result on a fresh clone without `private/`). Plumbing only: no product behavior, no new emulator capability. Capped at the items phases 40-41 depend on.

</domain>

<decisions>
## Implementation Decisions

### Claude's Discretion
All implementation choices are at Claude's discretion - pure infrastructure phase. Constraints from AGENTS.md and the v12 scope note apply: one canonical local command aligned with the fast required CI path; each gate gets a meaningful negative control; missing and skipped checks must be visible; cheap deterministic checks run before long suites; `private/` content is never committed or used in public CI; run the full local `cmake --workflow --preset ci` before the PR.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/gates/test_phase37_arm.py` and `tests/gates/test_phase37_compare.py`: existing Python unit tests, not yet registered with CTest.
- `tests/gates/phase37_arm.py` (subcommands `self-test`, `preflight`, `check-selector`, plus fast/lane/measure-cost runners) and `tests/gates/phase37_compare.py`: the receipt producers and consumers.
- `tests/gates.cmake`, `tests/ci_gates.cmake`, `tests/harness.cmake`: `gbl_add_test(NAME ... LABELS ... COMMAND ...)` registration pattern.
- `tests/inventory/ci.txt`: literal sorted snapshot of CTest registration with labels; must be updated with any new test.
- `scripts/verify-phase37-fast.sh`: existing fast-lane entry point.

### Established Patterns
- Hygiene-style negative/positive control pairs (`hygiene.nc.*`, `hygiene.pos.*`).
- Receipts live under ignored `private/`; ARM and compare read them, so fresh-clone behavior must be explicit.

### Integration Points
- CTest registration plus the CI inventory snapshot.
- Receipt kinds consumed by Phase 40-41 gates (fast, lane, measure-cost) in `phase37_arm.py` and `phase37_compare.py`.

</code_context>

<specifics>
## Specific Ideas

No specific requirements - open to standard approaches. Planning must carry verification early: a deliberately broken gate must fail the lane, and malformed, stale-digest, and wrong-schema receipts each need a rejecting negative control.

</specifics>

<deferred>
## Deferred Ideas

None - discussion stayed within phase scope

</deferred>
