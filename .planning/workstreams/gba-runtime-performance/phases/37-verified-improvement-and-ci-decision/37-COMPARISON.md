# Phase 37 matched Release comparison

## Verdict

**PERF-04 remains pending.** The required six-pair timing window did not start.
The baseline test-only CI build reached CTest, but CTest expanded the exact
three-name selector to a 31-case dependency closure. The run exited 8, included
missing test executables and failed gate/control tests, and did not produce the
required exact seven-case passing JUnit. The candidate CI test build, gameplay
routes, replays, and timed guest samples were therefore not run in this
collection.

The comparison is a retained refusal, not a performance result. The one-pair
smoke below is correctness evidence only and is excluded from any fresh
throughput statistic.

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

## CI selector and retained refusal

The test-only `GBL_LANE=ci` Release build used the same reconstructed source
rows and host/compiler/environment. The retained selector file contains only
these explicit names:

```text
time.events.refusal
dma.sound_refusal
determinism.phase10
```

The selector file SHA-256 is
`b950ef23e3a017ad3ba3d7b33d236af8fd463c2d5a491062d8df88ce8754e2f9`.
The preview command showed the full 31-name registered-test inventory, which
contained the requested names and the five fixture setup names. That preview
was treated as an inventory only. The actual CTest invocation used the same
selector file with `--tests-from-file` and wrote a fresh JUnit report.

Final refusal evidence:

- Receipt: `private/phase37-verified-improvement/evidence/run-20261205T011504Z-78345f6c1a/comparison.json`
- Final receipt SHA-256: `54f437a04591082843823ce881f6e2261c66a5fae39a50ae157c236dc55397c8`
- Original refusal SHA-256 before adding cleanup evidence: `c177c5992251431a491af99707e464e820f5c76241f8cf00338809c0944196f0`
- Post-check: `collection-postcheck.json`, SHA-256
  `67a87078a5ff150e878f86447525421aba61674cf6999253262c5c5073bb6391`
- JUnit: `baseline-ci-tests.xml`, SHA-256
  `795ffd169693c0b7336125d66fd403459afdadd57f3d3a29eaf2ed623a795506`
- CTest exited 8. Its own summary reports 38.28 seconds test time.
- The full collection returned in about 112 seconds. Configure reported 2.4
  seconds; the isolated focused-build duration was not persisted before the
  CTest refusal. No guest timing duration is applicable because no guest
  sample ran.

The JUnit contained 31 cases: 10 passed, 7 failed, and 14 were skipped. The
three explicitly selected tests plus the five named fixture setup tests form
the required seven unique cases; only five of those seven passed. The
additional 24 cases came from CTest's dependency closure.

| Test | Result | Retained reason |
|---|---|---|
| `time.events.order` | Passed | Deterministic equal-cycle priority order |
| `time.events.boundary` | Passed | Before/at/after, stale event, and reset |
| `time.events.refusal` | Passed | Named limits preserve machine and output state |
| `timer0.model.boundary` | Passed | Start phase, same-control, reload policy |
| `phase7.selection.control` | Passed | Exact-five selector controls passed |
| `dma.sound_refusal` | Skipped | Failed dependencies: `bus.waitcnt.boundary`, `bus.waitcnt.matrix`, `phase9.policy`, `phase9.selection.control` |
| `determinism.phase10` | Skipped | Failed phase 10/11/12 and PPU dependencies listed in the retained JUnit |
| `ppu.tracer` | Skipped | Failed phase 10/11 and PPU dependencies |
| `ppu.bg.tracer`, `ppu.bg.text`, `ppu.bg.affine`, `ppu.bg.bitmap`, `ppu.bg.controls`, `ppu.boundary`, `ppu.registers`, `ppu.refusal` | Skipped | CTest could not find the unbuilt `bus_test` executable |
| `ppu.latch` | Skipped | Failed phase 10 and PPU dependencies |
| `bus.waitcnt.matrix`, `bus.waitcnt.boundary` | Skipped | CTest could not find the unbuilt `bus_test` executable |
| `phase9.policy` | Failed | `phase9-policy: runtime-binary-missing` |
| `phase9.selection.control` | Failed | `phase9-selection-control: clean-twin-wrong-command` |
| `phase10.policy`, `phase10.policy.control` | Failed | `phase10-policy: authority-file-missing` at the absent `bus_test` build output |
| `phase10.selection.control` | Failed | `phase10-selection-control: clean-twin-wrong-command` |
| `phase11.selection.control` | Failed | `phase11-selection-control: clean-twin-wrong-command` |
| `phase12.selection.control` | Failed | `phase12-selection-control: clean-twin-wrong-command` |
| `phase9.dispute`, `dma.registers`, `dma.events`, `profile.lint`, `profile.nc.ppu_policy` | Passed | These extra dependency-closure tests passed |

The missing `bus_test` executable is a build-target coverage issue in the
expanded dependency closure. The `clean-twin-wrong-command` results are separate
selection-control failures; they are not guest-performance measurements.
Because the required test gate did not pass, no route/replay or paired timing
work followed. No retry was made.

## Cleanup and validation

Task-owned scratch for the final invocation is absent. The post-check confirms
that the owner-edited files, owner index entries, staged diff, unstaged diff,
and full index fingerprint match their pre-run values. No owner ROM, BIOS, or
save file was accessed. The production validator was invoked on the retained
receipt and returned the expected refusal:

```text
phase37: refused comparison-refused: ci-test-failed: baseline exact CI test selection exit=8
```

The smoke remains a correctness-only observation. PERF-04 stays pending until a
separately approved test route can satisfy the required CI gate and a complete
fresh six-pair comparison can run.
