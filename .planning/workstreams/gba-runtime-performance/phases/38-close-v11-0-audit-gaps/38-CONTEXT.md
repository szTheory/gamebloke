# Phase 38: Close v11.0 Audit Gaps - Context

**Gathered:** 2026-12-05 (fan-out synthesis of 4 read-only research agents; owner said "follow ur recs")
**Status:** Ready for planning

<domain>
Close audit blocker INT-1 and cheap tech debt from `v11.0-MILESTONE-AUDIT.md`. Goal and success criteria are in ROADMAP.md Phase 38.
</domain>

<decisions>
- D-01 Narrow, don't re-pin: in `tests/gates/phase37_arm.py` `run_admitted` (~lines 619-624) add `LIVE_UNCHECKED = frozenset({"AGENTS.md"})` next to OWNER_FILES. Keep `observed = sha_file(source_root/rel)` and `owner_overlays[rel]` so receipt keys are unchanged; skip only the `current != observed` refusal for LIVE_UNCHECKED files; record live hashes in `candidate_identity["owner_live_unchecked"]`. Do NOT edit the Phase 35 supplement or any pinned hash; do NOT exclude by glob/dir; do NOT exclude docs/* (unproven safe). Reason: nothing builds from AGENTS.md; reconstruction takes it from the supplement and is still checked against candidate_rows_sha256.
- D-02 Check `measure-cost` path (~line 1266, `copy_overlay`/`prepare_cost_candidate`): if it copies live owner files into clones and verifies rows, make it copy AGENTS.md from the supplement.
- D-03 Preflight: cheap check (script or `phase37_arm.py` subcommand) run first in `scripts/verify-phase37-fast.sh`: supplement manifest exists under private/phase35-matched-release-baseline/evidence; owner files hashed against supplement; clear messages ("private evidence missing, route is local-only" / "owner build file X drifted"). Fresh-clone reproducibility of private/ is NOT fixed (documented limitation).
- D-04 Negative control test: perturbing a build-relevant owner file (CMakeLists.txt) in a scratch copy still refuses `owner-overlay-mismatch`; AGENTS.md drift passes. Pure-Python, no private/ needed where possible (extend tests/gates/test_phase37_compare.py or add a sibling test). Do NOT wire into CTest/ci.txt in this phase (those files hold owner uncommitted edits) - record as debt.
- D-05 Land the PERF-04 candidate: `git apply --check` private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch to src/machine.c (digest 9fc42481... per 36-CANDIDATE.json); `gbl_preview_advance_to` (src/machine.c ~3226) works in place on the caller's preview; callers at ~3389, 3783, 4381 already pass throwaway copies. Add a refusal-postcondition test (mid-span failure e.g. event-dispatch limit / backward target leaves LIVE machine state unchanged) via an existing test file that is NOT owner-dirty (tests/libretro_frontend_test.c is owner-dirty: avoid). Keep baseline reconstruction by reverse-applying the digest-pinned patch so the comparison stays reproducible; ensure reconstruct_pair still works once the patch is already in the tree (apply/reverse logic must handle it) - verify before landing, cheapest check first.
- D-06 Receipts: after all driver edits are committed, re-run `scripts/verify-phase37-fast.sh` (~150s) so fast.json driver sha matches the committed driver; update digests/wording in 37-COMPARISON.md and 37-CI-DISPOSITION.md (patch landed; claim scoped to one host, fixture rkanoid-fast-smoke, core/neutral; no hosted claim; characterization-only PERF-05 unchanged). Then run the full diagnostics-arm CTest.
- D-07 Review: one focused code-review pass on phase37_arm.py final driver; refresh or mark 37-REVIEW.md superseded.
- D-08 Add short trust/limits note (receipts local, gitignored, digest-bound; tracked digests are trust anchor) in a Phase 37/38 doc instead of full SECURITY.md/VALIDATION.md. Fix STATE.md body "Phases Complete" discrepancy.
- D-09 Git hygiene: path-scoped `git add` only; never `git add -A`, stash, or revert. Owner's uncommitted files are off-limits: AGENTS.md, CMakeLists.txt, adapters/libretro/gamebloke_libretro.c, cmake/CheckContract.cmake, contracts/evidence.json, docs/evidence-contract.md, docs/retroarch-first-use.md, tests/gates/contract_case.cmake, tests/inventory/ci.txt, tests/libretro_frontend_test.c, .planning/sessions/. Stay on current branch gsd/phase-32-genre-distinct-homebrew (Phase 35-37 chain lives here). Do NOT push, open PRs, tag, or release (owner decides how the ~200-commit unmerged v7-v11 chain lands).
</decisions>

<deferred>
CTest/ci.txt wiring of python unit tests; `validate` subcommand for fast/lane/measure-cost receipts; hosted ARM lane run; fresh-clone reproducibility of private/ evidence; Phase 37 VALIDATION/SECURITY full docs.
</deferred>
