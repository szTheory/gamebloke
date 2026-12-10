# Deferred Items — Phase 46 Plan 02

Out-of-scope discoveries that were not fixed by this plan.

## Pre-existing failure: `hygiene.tree`

- **Observed during:** full `ctest -LE '^post$'` verification.
- **Failure:** `hygiene: home-path:` for
  `.planning/workstreams/bios-less-service-path/phases/45-*/45-0*.md`
  (e.g. `45-01-PLAN.md:63` contains `@~/.claude/...`).
- **Cause:** Phase 45 committed planning documents that embed absolute home
  paths; the hygiene tree gate rejects home paths.
- **Why not fixed here:** Phase 45 planning artifacts are outside this plan's
  scope. Fixing them means rewriting committed Phase 45 plans, which should be
  done by the owning gate/phase.
  status: acknowledged

## Pre-existing failure: `gates.phase44.trace.unit`

- **Observed during:** full `cmake --workflow --preset ci` verification.
- **Failure:** `test_repository_files_pass_the_checks` /
  `test_inventory_mutations_are_refused` — `check_inventory()` returns
  `row-position`.
- **Cause:** `tests/gates/test_phase44_trace.py` hardcodes that
  `gates.phase44.trace.unit gate,unit` must sit immediately between
  `gates.phase43.profile.unit gate,unit` and
  `gates.python.nc.broken_arm control,gate` in `tests/inventory/ci.txt`.
  Phase 45 later inserted `gates.phase45.records.routing` and
  `gates.phase45.records.unit` between them, so the neighbor assertion no
  longer holds.
- **Proof it predates this plan:** the same check fails against the base
  commit `38fdb8c` (`git show 38fdb8c:tests/inventory/ci.txt`): the row's next
  line is already `gates.phase45.records.routing gate,hygiene`.
- **Why not fixed here:** unrelated Phase 44/45 inventory-order contract; the
  Phase 46 plan only adds `cpu.hle.determinism` far from that region. Fixing
  it belongs to the owning gate (either relax the hardcoded neighbor check or
  update it to the current sorted order).
- **Impact on Phase 46:** none. `cpu.hle` (72 assertions) and
  `cpu.hle.determinism` pass; the pre-existing failure is the only CI failure.
  status: acknowledged
