# Deferred items

## Canonical CI hygiene findings

- **Status:** resolved
- **Observed during:** Plan 21-02 canonical `ci` workflow and the targeted `hygiene.tree` retest.
- **Finding:** the initial canonical workflow rejected absolute home-directory paths in historical Phase 20 and Phase 21 planning records. The failure was repaired after the Plan 21-02 execution summary was written.
- **Resolution:** the affected references were made repository-relative, the focused hygiene check passed, and the later canonical `cmake --workflow --preset ci` run passed with its `ci-post` inventory. It recorded 551 passing tests and 726 explicitly allowed skips, with no failures. See `21-VALIDATION.md` and the retained ignored `build/phase21-local/canonical-ci-rerun.log`.
- **Impact:** the initial failed run remains historical evidence only; it is superseded by the later complete workflow result. No open phase blocker remains.
- **Next action:** none. Preserve the initial failure and successful retry as separate observations.
