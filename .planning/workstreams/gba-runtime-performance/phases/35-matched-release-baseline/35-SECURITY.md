# Phase 35 Security Review

**Review:** ASVS Level 1  
**Verdict:** SECURED  
**Open high findings:** 0

## Registered Threats

| Threat | Disposition | Evidence |
|---|---|---|
| T-35-01 — Fixture, executable, and receipt identity | Closed | Receipt source, build, toolchain, executable, fixture, and Phase 36 handoff paths are independently anchored. Fixture authority paths are pinned before reads. Symlinked build components are refused before CMake, and a symlinked JUnit destination is refused before CTest. The recorded compile and Ninja command arrays must also equal their hash-checked evidence; tampering with either is rejected. |
| T-35-02 — Execution bounds | Closed | The process boundary, driver invocation, replay command, and direct collection command enforce finite positive timeouts with explicit ceilings. Nonfinite and oversized timeout controls refuse before launching a child. |
| T-35-03 — Owner source and retained evidence | Closed | Receipt and evidence output are constrained to the ignored private Phase 35 directory. The copied source overlay is limited to the ten approved owner files and five Phase 35 files. Supplement directories and files are checked before atomic replacement; symlinks are refused. |
| T-35-SC — Dependency surface | Closed, accepted in plan | No profiler or Python package was added. The existing digest-checked ARM toolchain and standard-library harness remain in use. |

## Verification

- The final canonical Phase 35 run completed and regenerated receipt SHA-256 `870724701c424d4c7cf2dd7072103a0b3187025acc0179861814454e6ddf5b5b`.
- The run preserved the original 25-sample collection and validated its fresh-state replays and short-work refusal. The one-row ARM CTest/JUnit gate was rerun.
- Receipt self-tests cover source/build/toolchain redirection, fixture and handoff path mutation, missing or altered evidence, malformed inputs, invalid timeout values, a timed-out child that ignores `SIGTERM`, delayed process creation, selector setup failure after launch, and short work reported alongside positive audio/video callbacks.
- `run_bounded()` carries the absolute collection deadline through each driver launch, combines it with the local process cap, and refuses expired budgets without a wait-time floor. It closes the owned process group in `finally`, escalates if descendants remain, and reaps the direct child even when selector setup fails. Malformed manifest path entries are rejected as typed validation errors.
- CLI negative controls refused infinite and oversized replay/collection timeouts and an unapproved output path. A process-boundary control confirmed invalid timeouts are rejected before `Popen`.
- Symlink controls confirmed refusal for source-supplement parents/files, build components, and the JUnit output path.
- The isolated clone accepted the canonical outer evidence destination and refused another destination without modifying the retained collection.
- Final receipt self-tests independently tampered with the receipt's recorded compile-command array and effective Ninja-command array while leaving their digests unchanged; both were refused as `wrong-build-identity`.
- The ten owner-edited tracked files remain outside the Phase 35 commits; the index was empty during the audit.

The sample matrix was not repeated during hardening. Existing measurements remain bound to both the as-run source manifest and the collection source manifest; subsequent changes are recorded only for the allowed metadata paths.

## Security Audit 2026-12-04

| Metric | Count |
|---|---|
| Threats found | 4 |
| Closed | 4 |
| Open | 0 |
