# Phase 37 matched Release comparison

## Verdict

**PERF-04: verified improvement (local, one host).** Six adjacent, balanced,
unprofiled Release pairs of the reconstructed Phase 35 baseline and the Phase 36
candidate ran on the same macOS arm64 host after the required CI test gate
passed. Every pair favored the candidate; guest work and outputs were equal in
all six pairs.

| | Baseline | Candidate |
|---|---:|---:|
| Median FPS (6 samples) | 4.307 | 7.457 |
| Min–max FPS | 4.172–4.464 | 7.312–7.669 |
| Within-variant spread | 0.292 | 0.357 |

- Median gain 3.150 FPS (+73.1%); median paired delta 3.172 FPS; per-pair deltas
  2.954–3.346 FPS, all positive.
- The gain is roughly ten times the larger within-variant spread. The fresh
  baseline range (4.172–4.464) sits just below the historical Phase 35 core/neutral
  range (4.516–4.654, five samples) and does not overlap it, so host state differed
  slightly between sessions. The claim therefore rests on the same-session
  adjacent pairs, not on the historical rows.
- Scope: core/neutral profile, `rkanoid-fast-smoke` fixture, 120 measured frames
  after warm-up, mask 0 throughout. This is not an adapter, audio, video, other
  game, other host, or hosted-runner claim. Hosted-runner variance is unmeasured.
- Receipt: `private/phase37-verified-improvement/evidence/run-20261205T041647Z-cc5b8e36b6/comparison.json`
  (SHA-256 `68f8245e5daf4527a97a22452799371d35ec59ec88851fa679cbe2e1288a7d83`).
  `phase37_compare.py validate --self-test` accepted it and refused all four
  tampering controls. Total collection wall time 751.6 s; paired window 316.6 s.

## Phase 38 update

- The candidate patch is landed in tracked `src/machine.c` at commit `1126793`;
  the landed file hash (`f9b2328a43637850fe838c417d7699035cb9bbf0471074eeb21a43347fb33703`)
  equals the candidate row.
- `reconstruct_pair` still reproduces baseline and candidate from the pinned Phase 35
  head with the landed patch in the tree (Plan 38-02: reverse check passed, candidate
  rows `96d8ae57...f97`, patch `9fc42481...a6348`).
- The six-pair comparison receipt is unchanged: `comparison.json` recomputed SHA-256
  is `68f8245e5daf4527a97a22452799371d35ec59ec88851fa679cbe2e1288a7d83`.
- Scope is unchanged and the verdict numbers are not altered: one host,
  `rkanoid-fast-smoke`, core/neutral profile, mask 0. Not an adapter, audio, video,
  other-host or hosted-runner claim.

## Source and build authority

- Phase 35 receipt source head: `98cc58281fca4d1689003b52029343ed4a8cc150`.
- Reconstructed baseline source rows: `f9a4e0c1e539d0afe3904eb48baad4a5118938cdde4f71c6463e832bfe85c409`.
- Reconstructed candidate source rows: `96d8ae57db368c40dd5852a350417888e0036d1eb8f685d4e762f69c94155f97`.
- Phase 36 candidate patch SHA-256: `9fc424812be460c96c78389bc02e6e60a1c376d4a45703b59378648f61ea6348`.
- The patch changes only `src/machine.c`; reverse-apply and source-fingerprint checks passed.
- The host was macOS arm64 with Apple Clang 21, CMake 4.4.3, Ninja 1.13.2,
  Release configuration, and the pinned Phase 35 toolchain.

Preflight tampering controls refused a changed mode, changed manifest row,
changed patch bytes, stale candidate rows, malformed or wrong-source build
fingerprints, missing fingerprints, and unrelated flag changes. The validated
build-fingerprint macro was the only allowed command-token substitution:

| Command set | Baseline value | Candidate value | Occurrences |
|---|---|---|---:|
| `compile_commands` rows 15, 36, 37, 38 | `0.0.0+g98cc58281fca.s2b31580c997e` | `0.0.0+g98cc58281fca.s95728f76a711` | 4 |
| `effective_target_commands` rows 0–2 | `0.0.0+g98cc58281fca.s2b31580c997e` | `0.0.0+g98cc58281fca.s95728f76a711` | 3 |

Each value names the same receipt source head and has the required 12-hex
suffix. Every other normalized command token and metadata field matched exactly.

## Smoke evidence

The bounded smoke receipt is
`private/phase37-verified-improvement/evidence/run-20261205T001259Z-5b4bad5de8/smoke.json`
(SHA-256 `6fc388d19cda80070e7c3e5da4368adbcac8abb647b75fb817421be1a5017f9a`).
Both reconstructed unprofiled Release builds completed. Their one adjacent
neutral pair had equal guest work and outputs and a 5.15 ms launch gap. The
observed rates were 4.5604 and 7.7990 FPS for that single pair; these values
are not a comparison result and are excluded from the six-pair statistics.

The receipt-bound historical Phase 35 core/neutral five-sample range is
4.5156–4.6544 FPS (spread 0.1388 FPS). No fresh six-sample-per-variant range
exists, so no gain or regression can be stated.

## CI gate (resolved)

The earlier collection (`run-20261205T011504Z-78345f6c1a`) was refused because the
harness built only `timer_test`, `dma_test` and `determinism_test`, while the
three-name selector (`time.events.refusal`, `dma.sound_refusal`,
`determinism.phase10`) expands through CTest fixtures to a 31-test closure that
includes `bus_test`-based and policy/selection-gate tests. That run's CTest exit 8
(10 passed, 7 failed, 14 skipped) was a build-coverage defect in the comparison
harness, not a product failure and not a performance result.

Fixes in `tests/gates/phase37_compare.py`:

1. Build the full `GBL_LANE=ci` Release tree (as CI does) instead of three targets.
2. Require the JUnit to contain exactly the previewed closure, include all seven
   required names, and have no failed, errored or skipped case (previously it
   demanded exactly seven cases, which a correct closure cannot satisfy).
3. Record `platform.platform()` as host/build `system`, matching the Phase 35
   receipt (`macOS-26.6.2-arm64-arm-64bit-Mach-O`); the previous `Darwin` value
   made the host check refuse a matching host.

Result: both variants' CI JUnit has 31 cases, all passing, none skipped (baseline
CTest 57.6 s, candidate 59.1 s; configure about 2.5 s; build 6.8 s and 7.5 s on
the incremental tree). Selector file SHA-256
`b950ef23e3a017ad3ba3d7b33d236af8fd463c2d5a491062d8df88ce8754e2f9`; JUnit digests
`05097c5b6e85985c20f0cc6e9568c5754e70f22329a36b57b331762cad6c4ab2` (baseline) and
`dfebfd62153b0ee4c77139915444f62c63dfc246c40314903c1bb12203567cf9` (candidate).
The `clean-twin-wrong-command` failures in the earlier run were a consequence of
the partial build and no longer occur.

The focused `homebrew.rkanoid.gameplay` route passed for both builds (changed-input
frame differs, replay equal, short-work control refused as required). The
right and right-repeat frame hashes match and differ from no-right in both builds.

## Cleanup and validation

Owner-edited files and the Git index were unchanged by the collection; no owner
ROM, BIOS or save was accessed. Earlier refusal receipts
(`run-20261205T011504Z-78345f6c1a`, `run-20261205T040037Z-53ba25704b`,
`run-20261205T040337Z-8ec9e0575b`) are retained as history; the last two were
validator defects fixed above, found before any timed pair.
