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

### CR-02: Alternate probe authorization skipped blocker artifact verification

The alternate-probe gate now validates the primary first-blocker claim with
`_verify_claim`, including containment and SHA-256 verification of the referenced
evidence artifact. The generated route-policy controls now reject a missing artifact
and a mismatched artifact digest while admitting the matching artifact. This prevents
a valid attempt receipt from authorizing the alternate when the blocker evidence has
been removed or changed.

Validation passed:

- Generated controls: `tracer` (2), `admission-and-outcomes` (9), `route-policy` (7),
  `scene-policy` (3), and `handoff-policy` (3).
- The focused route-policy control passed its missing-file, wrong-digest, and matching-
  digest cases.
- Regression gate: `sh scripts/verify-phase12-fast.sh` passed the exact inherited selector set.
- Stored private receipt validation passed for primary, Hamtaro, and handoff after the
  source change. These checks verify existing evidence and do not launch a guest.

The canonical CI workflow was not repeated for this source-only Python policy fix: its
registered test inventory does not include `tests/retail_triage_local_test.py`, while the
focused generated controls and configured regression gate directly exercise the changed
behavior. The canonical workflow had passed earlier in this phase before this fix.

## Review Follow-Up — 2026-11-30

### CR-03: Bind roles to exact private local images

The helper now reads `private/owner-roms/phase24-candidate-bindings.json`, which separately
binds each of the three approved roles to its exact direct `.gba` path, byte length, digest,
and fixed header. The manifest cannot choose a different file or replace its own digest as
the authorization source. Missing or mismatched bindings refuse before the runner starts.
Fixed header tuples are also checked against cartridge bytes; manifest source labels remain
provenance only. The private receipt records local-use authority only and makes no claim
about external source, license, or redistribution rights.

### WR-01, WR-02, WR-03: Reject malformed or stale route ordering evidence

Preflight records now require supported states, integer timestamps, and a valid manifest
digest. Nanosecond timestamps order records written in the same second. Saved `MISSING` or
`REFUSED` outcomes are rechecked against current inputs before they allow the independent
Hamtaro route; any verification error blocks the route. The unused unchecked attempt loader
was removed.

Generated controls prove that same-header content changes fail against the separate digest
binding, a same-second newer record wins, malformed JSON types are ignored, and a verification
error cannot unlock Hamtaro.

Validation passed on the existing Release runner:

- Generated-only groups: `tracer` (2), `admission-and-outcomes` (13), `route-policy` (9),
  `scene-policy` (3), and `handoff-policy` (3).
- Python syntax compilation and scoped `git diff --check` passed.
- Canonical local CI passed on rerun: 551 tests ran, 726 toolchain-dependent checks were
  permitted skips, and the final inventory check passed. The first run failed only because
  the earlier syntax check had left two `.pyc` files; those task-created files were removed,
  the signature check passed, and the full workflow then passed.
- No game, BIOS, or save was run.

### Scope note

While finding the approved role headers, header metadata from other direct `.gba` files in
the authorized folder was read accidentally. The file names under subdirectories were also
listed during the initial manifest search, but their contents were not opened. No out-of-scope
file was hashed or run. This exceeded the Phase 24 three-role limit; no further out-of-scope
content was accessed.
