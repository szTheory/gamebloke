# Phase 49: Evidence, CI, and Close-out - Context

**Gathered:** 2026-12-09
**Status:** Ready for planning

<domain>
## Phase Boundary

Close out v14.0: state the exact evidence ceiling in docs and the milestone
record, preserve the `agb` v16 evidence, and claim no Nintendo BIOS equivalence,
compatibility, accuracy, playability, real-time behavior, or presentation. Pass
gate, hygiene, and diagnostic checks. Land the `gates.phase44.trace.unit` timeout
recalibration in a separate PR, not mixed with HLE behavior. Create no tag and no
release. The milestone audit records the ceiling and the open owner gates.

</domain>

<decisions>
## Implementation Decisions

### Evidence ceiling record
- Add `docs/v14.0-evidence-ceiling.md` as the milestone evidence record, stating
  the exact ceiling: the named HLE subset (`hle:cpuset`, SWI 0x0B) executes
  deterministically for owned synthetic ROMs, and one owner-authorized local
  Golden Sun replay under `agb-hle` advanced past SWI 0x0B to the next named stop
  (`no-bios-irq`, PC 0x08006866, 198,573 cycles) on one build/host. It states the
  explicit non-claims and that the `agb` v16 profile and evidence are unchanged.
  — **Reversibility:** costly — the record is the public evidence statement.
- Update `docs/evidence-contract.md` and `docs/profile-agb-hle.md` only where
  needed to match the ceiling and remove any stale or overclaiming prose.

### CI timeout recalibration (separate PR)
- Change `tests/ci_gates.cmake` `gates.phase44.trace.unit` TIMEOUT from 60 to 45
  on a separate branch off `origin/main`, with no HLE changes, and open a PR via
  `gh`. Do not mix it with the milestone branch. Enable auto-merge only if the
  repository rules allow it; otherwise leave the PR open and record it.
  — **Reversibility:** costly — a pushed branch/PR is outward-facing.

### Close-out checks
- Run the full ci workflow, the hygiene workflow, and the diagnostics workflow
  (diagnostics may skip when the ARM toolchain is absent; record the skip).
- Verify no tag and no release were created; verify `profiles/agb.json` and its
  evidence are unchanged.
- The milestone audit (lifecycle step) records the ceiling and the open owner
  gates: presentation/playability/real-time remain `blocking-human`.

### Decided autonomously
- [Docs] Q: "Where does the milestone evidence record live?" → Selected: "`docs/v14.0-evidence-ceiling.md` plus targeted updates to the existing docs" — a docs choice.
- [PR] Q: "How is the timeout change isolated?" → Selected: "separate branch off `origin/main`, one-line change, PR via `gh`" — the phase criterion.
- [Checks] Q: "Which workflows prove close-out?" → Selected: "ci + hygiene + diagnostics, recording toolchain skips" — the phase criterion.

### Claude's Discretion
- The exact doc headings/wording, the branch name, and the PR body, provided the
  ceiling and non-claims are exact and no tag/release is created.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `docs/evidence-contract.md` — result/claim contract; already states the Phase 46
  ceiling.
- `docs/profile-agb-hle.md` — profile narrative; already says dispatch is shipped
  and labels the cycle policy project-selected.
- `tests/gates/phase48_replay.py` — the pattern for a hermetic text gate with
  required phrases and forbidden overclaims.
- `tests/ci_gates.cmake:262-266` — `gates.phase44.trace.unit` with TIMEOUT 60.
- `CMakePresets.json` — ci, hygiene, diagnostics workflows.
- `.planning/workstreams/bios-less-service-path/ROADMAP.md` — the milestone goal,
  evidence ceiling, and owner gates.

### Established Patterns
- Milestone evidence records state one build/host and explicit non-claims.
- Separate concerns land in separate PRs; no tag/release unless authorized.
- Open owner gates stay visible as `blocking-human`.

### Integration Points
- `docs/v14.0-evidence-ceiling.md` + a hermetic gate.
- `tests/ci_gates.cmake` (separate branch).
- `gh` PR for the timeout change.
- Lifecycle audit/complete/cleanup after the phase.

</code_context>

<specifics>
## Specific Ideas

- Ceiling: named HLE subset deterministic for owned synthetic ROMs; one local
  Golden Sun replay advanced past SWI 0x0B to the next named stop on one
  build/host.
- Non-claims: no Nintendo BIOS equivalence, compatibility, accuracy, playability,
  real-time behavior, or presentation.
- Preserve `agb` v16 profile/evidence; no tag or release.

</specifics>

<deferred>
## Deferred Ideas

- Presentation/playability/real-time qualification (blocking-human owner gates).
- Other BIOS services (v2).
- Save media, license/release publication.
- Post-fix performance re-profile.

</deferred>
