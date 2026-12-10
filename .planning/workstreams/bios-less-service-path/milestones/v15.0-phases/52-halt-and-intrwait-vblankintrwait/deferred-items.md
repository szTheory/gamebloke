# Deferred items — Phase 52 Plan 04

Out-of-scope findings discovered while running the plan's canonical lane. Per the
executor scope boundary, these were not fixed here.

## hygiene.tree fails on pre-existing absolute home paths in planning docs

- **Gate:** `cmake --workflow --preset ci` → `hygiene.tree` (test #292)
- **Findings:**
  - `.planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-VERIFICATION.md:57`
  - `.planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-PATTERNS.md:7`
- **Evidence this predates plan 52-04:** both lines are byte-identical at the plan's
  base commit `cef5df28` (`git diff --stat cef5df28 -- <both files>` is empty), and
  plan 52-04 changed neither file.
- **Impact:** the canonical lane is red on a tree-hygiene rule unrelated to the
  contract and profile text changed by this plan. The focused gates
  (`hle.lint`, `profile.lint.agb-hle`, `gates.hle.parity.unit`,
  `gates.hle.evidence.unit`) pass.
- **Suggested owner/next action:** replace the absolute home-directory paths with
  repo-relative paths in the two planning artifacts, then re-run the canonical lane.
  `51-VERIFICATION.md` is a historical verification record, so its edit should be
  made deliberately by whoever owns that record.
  status: acknowledged
