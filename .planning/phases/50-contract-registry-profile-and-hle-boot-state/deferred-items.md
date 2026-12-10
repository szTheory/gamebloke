# Deferred items — Phase 50

Out-of-scope discoveries logged during execution. Do not fix in the current plan.

## Pre-existing: `hygiene.tree` fails on a planning research document

- **Found during:** 50-01 full `cmake --workflow --preset ci`
- **Finding:** `hygiene: home-path: .planning/research/v15.0-first-visible-session/PITFALLS.md:666`
- **Cause:** The line `| Absolute paths | Plan artifacts embed an absolute home-directory path | ...` contained a literal home-path example. The file was committed in `09261e7b` (`docs: complete v15.0 project research`), before this plan.
- **Why deferred:** Not caused by 50-01 changes; `.planning/research/` is outside this plan's file set. The executor scope rule leaves pre-existing failures untouched.
- **Status:** Resolved in `d78ea00b`; the research line now uses a descriptor instead of a literal path.
- **Suggested fix:** Replace an absolute home-directory path example with a repo-relative or `<home>/...` form, or teach the hygiene scanner to ignore fenced/inline code examples in research documents.
- **Impact:** The canonical CI workflow stops at `hygiene.tree`. Every other test passes (`ctest --preset ci -E '^hygiene\.tree$'` → 1322/1322).
