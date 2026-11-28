# Phase 24 Code Review Fixes

## Fixed Issues

### CR-01: Stored route evidence is not bound to the current input schedule

The runner now binds each admission and saved receipt to the current manifest digest. Before an
attempt contributes to route, scene, or alternate-probe policy, the stored receipt and its artifacts
are fully verified against the current preflight admission, including candidate, image, input file,
canonical timeline, profile, and build. A changed manifest invalidates prior route evidence and
prevents launching the conditional alternate from a stale blocker decision.

Added `test_changed_input_manifest_invalidates_route_and_alternate_authorization` to the generated
`route-policy` controls. It persists primary-blocker evidence, changes the manifest input schedule,
and checks that the old attempts are rejected, route verification is incomplete, and alternate
probe authorization is denied.

Validation passed:

- Generated controls: `tracer` (2), `admission-and-outcomes` (9), `route-policy` (6), `scene-policy`
  (3), and `handoff-policy` (3).
- Canonical CI: `cmake --workflow --preset ci` passed; its selected inventory reported 551 tests
  run and 726 permitted skips out of 1,277 registered checks.
- Regression gate: `sh scripts/verify-phase12-fast.sh` passed the exact inherited selector set.

No private ROMs, BIOS, saves, or gameplay probes were used for these checks.
