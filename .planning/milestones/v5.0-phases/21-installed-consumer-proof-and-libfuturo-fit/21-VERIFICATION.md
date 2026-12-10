---
phase: 21-installed-consumer-proof-and-libfuturo-fit
verified: 2026-11-24T14:59:12Z
status: passed
score: 7/7 must-haves verified
covered_files:
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-01-PLAN.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-01-SUMMARY.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-02-PLAN.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-02-SUMMARY.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-DIAGNOSTIC-NOTICE.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-REVIEW-DISPOSITION.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-REVIEW.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-SECURITY.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-VALIDATION.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/LIBFUTURO-FIT.md
  - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/fixture-manifest.json
  - CMakeLists.txt
  - build/ci/junit.xml
  - build/phase21-local/canonical-ci-rerun.log
  - build/phase21-local/evidence/20261124T081236Z-34960/control-results.txt
  - build/phase21-local/evidence/20261124T081236Z-34960/fit-validation.log
  - build/phase21-local/evidence/20261124T081236Z-34960/identity-and-replay.txt
  - build/phase21-local/evidence/20261124T081236Z-34960/manifest-validation.txt
  - build/phase21-local/evidence/20261124T081236Z-34960/package-inputs.txt
  - build/phase21-local/evidence/20261124T081236Z-34960/proof.json
  - build/phase21-local/evidence/20261124T081236Z-34960/run-1/audio.s16le
  - build/phase21-local/evidence/20261124T081236Z-34960/run-1/frame.bgr555le
  - build/phase21-local/evidence/20261124T081236Z-34960/run-1/observations.json
  - build/phase21-local/evidence/20261124T081236Z-34960/run-2/audio.s16le
  - build/phase21-local/evidence/20261124T081236Z-34960/run-2/frame.bgr555le
  - build/phase21-local/evidence/20261124T081236Z-34960/run-2/observations.json
  - build/phase21-local/evidence/20261124T081236Z-34960/timing-control/observations.json
  - build/phase21-local/evidence/20261124T145718Z-93431/control-results.txt
  - build/phase21-local/evidence/20261124T145718Z-93431/fit-validation.log
  - build/phase21-local/evidence/20261124T145718Z-93431/identity-and-replay.txt
  - build/phase21-local/evidence/20261124T145718Z-93431/manifest-validation.txt
  - build/phase21-local/evidence/20261124T145718Z-93431/proof.json
  - build/phase21-local/evidence/20261124T145718Z-93431/run-1/audio.s16le
  - build/phase21-local/evidence/20261124T145718Z-93431/run-1/frame.bgr555le
  - build/phase21-local/evidence/20261124T145718Z-93431/run-1/observations.json
  - build/phase21-local/evidence/20261124T145718Z-93431/run-2/audio.s16le
  - build/phase21-local/evidence/20261124T145718Z-93431/run-2/frame.bgr555le
  - build/phase21-local/evidence/20261124T145718Z-93431/run-2/observations.json
  - build/phase21-local/evidence/20261124T145718Z-93431/timing-control/observations.json
  - docs/core-api-v1.md
  - examples/installed-consumer/CMakeLists.txt
  - examples/installed-consumer/README.md
  - examples/installed-consumer/consumer.c
  - include/gamebloke/gamebloke_v1.h
  - scripts/check-installed-consumer.cmake
  - scripts/check-installed-consumer.sh
  - tests/fixtures/phase21_diagnostic.c
covered_digest: "v4:sha256:5b3509d25749e866ad4144bebd6ca344a0047a60591e94627dedd43a7e3ba123"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: "7/7 must-haves verified"
  gaps_closed: []
  gaps_remaining: []
  regressions: []
decision_coverage:
  honored: 0
  total: 0
  not_honored: []
human_verification:
  - test: "Review whether each measured observation and public contract citation supports its fit or gap and the requested follow-up. Treat any later dependency or contract adoption as an explicit owner decision outside this phase."
    expected: "The four fit comparisons and follow-ups are supported by the measured consumer proof and cited LibFuturo sources; this review does not approve adoption."
    why_human: "Whether the evidence justifies an integration recommendation is engineering judgment; the plan explicitly assigns this review to a human."
---

# Phase 21: Installed Consumer Proof and LibFuturo Fit Verification

**Phase Goal:** A developer can reproduce machine-level evidence through a relocated, public-only C consumer and assess LibFuturo with results from that consumer.
**Verified:** 2026-11-24T14:59:12Z
**Status:** human_needed
**Re-verification:** Yes — evidence documents corrected and the focused consumer check passed again; implementation source is unchanged.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | A developer can independently build and run the C17 consumer outside the source and build trees against only the relocated installed public package. | ✓ VERIFIED | `examples/installed-consumer/CMakeLists.txt` sets strict C17 and links only `gamebloke::api`; the runner installs `GameblokeCoreApi`, moves the prefix, copies consumer sources to a separate temporary path, clears ambient package paths, configures with `gamebloke_DIR:PATH`, and checks resolved package/compiler/link paths. The retained `package-inputs.txt` records external source, build, and working directories under `/private/var/.../gamebloke-phase21-*`; `package-missing.log` records the missing-package negative control. |
| 2 | The local proof verifies and uses the original BIOS-free fixture within its authorized scope, with source, recipe, identity, expected behavior, and rights recorded. | ✓ VERIFIED | `fixture-manifest.json` records source revision `df81ca48...`, source SHA-256 `1b489e35...`, C17 recipe/toolchain, 1,024-byte fixture SHA-256 `761db470...`, `agb` v16 direct start, ROM-only, no BIOS, expectations, no asserted license, redistribution `unknown`, and local-only owner authorization. `scripts/check-installed-consumer.cmake` validates the cited commit/source bytes, fixture digest, notice scope, and ignored/untracked location before admission. `git check-ignore` confirms the proof and ROM remain in ignored `build/`; neither is tracked. |
| 3 | Fresh runs with the same timed input and bounded work reproduce the guest result and literal raw A/V expectations independently of hashes. | ✓ VERIFIED | In the final retained proof, two fresh observations and full A/V files compare byte-for-byte. The guest reports case 21001 PASS at 197,285 cycles under the 300,000-cycle ceiling, after 17,957 instructions; the timing control moves A from cycle 1,024 to 1,536 and returns guest FAIL with final mask 2. The manifest checker decodes literal row-1 pixels `0x001f`, `0x03e0`, `0x0000`; raw bytes at offset 480 are `1f 00 e0 03 00 00`. At audio indexes 7 and 15 the signed pair is `(8192, -6144)`; raw bytes are `00 20 00 e8`. The complete frame is 76,800 bytes; audio is 385 stereo frames / 1,540 bytes at the recorded 512-cycle cadence. |
| 4 | Installed API invalid-size, capacity, and exhausted-work requests return the documented statuses without changing public observations or caller buffers. | ✓ VERIFIED | `proof.json#/refusal_proof/cases` records `content_refused` for short ROM, `invalid_argument` for the undersized descriptor, `insufficient_capacity` for short audio/video, and `work_exhausted` for the bounded request. The cases compare every public observation before/after and caller/result canaries; the exhausted request commits zero cycles. The matching predicates run in `consumer.c` refusal helpers and the report checker requires the exact five cases/statuses. |
| 5 | Valid retries after refusals produce results equivalent to clean reference execution. | ✓ VERIFIED | Every refusal record reports `retry.matches_clean_reference: true`; normal retries return the full 1,540-byte audio output and 76,800-byte frame at the same guest endpoint. The separate positive bounded probe completes 128 units at cycle 1,214 within 2,048 cycles and records two audio frames. `consumer.c` compares result structures, complete observations, media bytes, and tails to the clean reference. |
| 6 | Missing package files, changed provenance/authorization, and wrong guest or media expectations fail at their affected checks. | ✓ VERIFIED | `control-results.txt` records expected missing-package refusal, fixture/source identity and permission drift rejection, audio/video mutation rejection, canary rejection, FIFO and symlink refusals, and fit digest/dimension/heading controls. The final checker rechecks exact package inventory and current fit bindings. These controls are separate from the positive assertions. |
| 7 | The LibFuturo assessment uses the actual installed proof, compares input timing, bounded work, output ownership, and evidence semantics, and separates measurement, source inspection, inference, and future decisions. | ✓ VERIFIED | `LIBFUTURO-FIT.md` contains the four required ordered sections and a recommendation, cites proof paths and `docs/core-api-v1.md`, `include/libfuturo/libfuturo.h`, `docs/contract.md`, and profile/registry files. Its normalized proof digest matches the final receipt (`645f8466...`); current consumer, header, fixture, and relevant LibFuturo fingerprints match its bindings. It states the inspected registry has no GBA/AGB profile and limits conclusions to inspected sources. It does not recommend or claim adoption, package availability/qualification, hardware qualification, or Playstead integration. |

**Score:** 7/7 truths verified (0 present, behavior-unverified).

All five roadmap success criteria and plan-specific details are covered. No code-backed gap remains. Hardware qualification is `unknown`. Any later LibFuturo adoption or contract change, package/distribution qualification, or Playstead integration remains a separate owner decision outside this phase.

### Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `examples/installed-consumer/CMakeLists.txt` | Independent strict C17 consumer linked to installed target | ✓ VERIFIED | Substantive CMake project uses config-mode `find_package(gamebloke CONFIG REQUIRED)` and links only `gamebloke::api`. |
| `examples/installed-consumer/consumer.c` | Public lifecycle, timed input, bounded execution, raw A/V and refusal proof | ✓ VERIFIED | Uses the public header and `gbl_v1_*` API; checked file input, paired allocator accounting, literal media predicates, canaries, and retries are implemented. |
| `examples/installed-consumer/README.md` | External build/run instructions and scope | ✓ VERIFIED | Documents command, dependencies, ABI assumptions, evidence, local-only rights, and qualification limits. |
| `scripts/check-installed-consumer.sh` | Local fixture, relocation, isolation, replay, and negative controls | ✓ VERIFIED | Rejects CI before filesystem work; confines ROM/evidence to ignored build output and package/source/build paths to invocation-owned scratch. |
| `scripts/check-installed-consumer.cmake` | Manifest, literal evidence, refusal, and fit validation | ✓ VERIFIED | Parses manifest and consumer observations, checks raw byte offsets and proof/source bindings, and rejects malformed fit headings and stale evidence. |
| `tests/fixtures/phase21_diagnostic.c` | Bounded original diagnostic generator | ✓ VERIFIED | C17 generator builds bounded guest bytes and emits only to the assigned ignored fixture path. |
| `.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/fixture-manifest.json` | Fixture provenance, build recipe, rights, machine, and expected result | ✓ VERIFIED | Fields are present, substantive, and consumed by the manifest/evidence checker. |
| `.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-DIAGNOSTIC-NOTICE.md` | Local authorization and license status | ✓ VERIFIED | States local Phase 21 only, no asserted public license, unknown redistribution, and no public CI/upload/redistribution permission. |
| `.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/LIBFUTURO-FIT.md` | Proof-bound four-dimension assessment | ✓ VERIFIED | Complete evidence-backed report; the mechanical checker validates section order, references, identities, and proof digest. |

`gsd-tools query verify.artifacts` reported all 6/6 Plan 21-01 and 3/3 Plan 21-02 artifact checks passed. Cross-file links below were then traced manually because the generic key-link checker only searched for literal target strings in each source file.

### Key Link Verification

| From | To | Via | Status | Details |
|---|---|---|---|---|
| `examples/installed-consumer/CMakeLists.txt` | `CMakeLists.txt` | `GameblokeCoreApi` export | WIRED | Root CMake exports `gamebloke_core` as `gamebloke::api` and installs the public header, archive, and config under the component; the consumer discovers and links that imported target. |
| `examples/installed-consumer/consumer.c` | `include/gamebloke/gamebloke_v1.h` | Public include and opaque calls | WIRED | Includes only `gamebloke/gamebloke_v1.h` for Gamebloke and creates, loads, inputs, advances, observes, reads video, and destroys through `gbl_v1_*`. |
| `scripts/check-installed-consumer.sh` | `examples/installed-consumer/CMakeLists.txt` | External configure with moved prefix | WIRED | Copies the CMake project and consumer to external scratch, then configures after moving the install prefix with ambient package discovery disabled. |
| `scripts/check-installed-consumer.cmake` | `fixture-manifest.json` | Source, ROM, rights, and result checks | WIRED | The shell runner passes `GBL_MANIFEST`; CMake reads and validates its revision/digests, grant, expected semantic values, and raw bytes. |
| `examples/installed-consumer/consumer.c` | `docs/core-api-v1.md` | Status, observation, capacity, and retry contracts | WIRED | The public calls and refusal/status expectations match the documented API and public header declarations; the consumer does not depend on private machine structures. |
| `LIBFUTURO-FIT.md` | `scripts/check-installed-consumer.cmake` | Four anchored dimensions and proof binding | WIRED | `--check-fit` passes the report to the checker, which reads the fresh normalized proof, validates its exact digest and identities, and checks dimension order, profile/source references, and refusal evidence. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|---|---|---|---|---|
| `consumer.c` | `rom_bytes` | Checked regular-file read, then copied by the public ROM-load API | Yes; bytes originate from the local manifest-verified fixture | ✓ FLOWING |
| `consumer.c` | `audio_bytes`, `video_bytes` | Public advance audio span and `gbl_v1_read_video` into caller-owned storage | Yes; returned Gamebloke machine output, checked against literal values | ✓ FLOWING |
| `consumer.c` | observations JSON | Public observation/result fields, submitted timeline, and values decoded from raw media buffers | Yes; values are serialized from measured API outputs | ✓ FLOWING |
| `check-installed-consumer.cmake` | manifest/result comparisons | Manifest JSON, run observations, raw media files, source snapshot, and installed package inputs | Yes; rejects identity or value mismatches rather than substituting defaults | ✓ FLOWING |
| `LIBFUTURO-FIT.md` | fit evidence | Bound proof receipt and named read-only LibFuturo source fingerprints | Yes; distinguishes measured evidence from source-based inference | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command / evidence | Result | Status |
|---|---|---|---|
| Relocated consumer, timed guest behavior, literal A/V, refusals/retries, negative controls, and fit binding | Recorded final `sh scripts/check-installed-consumer.sh --negative-controls --check-fit`; `build/phase21-local/evidence/20261124T081236Z-34960/` | Passed; normalized receipt digest `645f8466cd04189c174fe6df47046882fe74e65b8fceb62c4850d30882430651`; current implementation hashes still match the receipt bindings. Two fresh raw outputs compare exactly; the independent timing control returns guest FAIL. | ✓ PASS |
| Canonical CI workflow | Recorded `cmake --workflow --preset ci`; `build/phase21-local/canonical-ci-rerun.log` and `build/ci/junit.xml` | Passed through `ci-post`. JUnit: 551 passed, 726 explicitly allowed skips, 0 failures/errors; the post inventory accepted exactly those counts. The earlier hygiene failure was resolved before this final run. | ✓ PASS |
| Manifest-gated cross-phase regression retry | `21-VALIDATION.md` record for `sh scripts/verify-phase12-fast.sh` | The initial 600-second attempt timed out without a reported failing test; the authorized 1,800-second retry passed Phase 7–11 inherited closure and the exact eight Phase 12 selectors, with no skips in those selectors. | ✓ PASS |
| Audit corrections: manifest/notice identity and LibFuturo refusal wording | `sh scripts/check-installed-consumer.sh --negative-controls --check-fit` | Passed at `build/phase21-local/evidence/20261124T145718Z-93431/`; the notice and manifest now name the same diagnostic source revision/digest, and the fit report covers post-start native output-full behavior. Proof and generated fixture digests remain unchanged. | ✓ PASS |

The final focused proof took 20 seconds and is reused from the requested retained evidence; it was not rerun during verification because the implementation inputs are unchanged. The final canonical workflow was also not repeated.

### Probe Execution

Not applicable. Neither plan declares a `probe-*.sh` path, and no conventional probe script is present for this phase.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| CONS-01 | 21-01 | Build and run the public C consumer outside source/build trees from relocated installed package | ✓ SATISFIED | Strict C17 target, exact component inventory, moved package and consumer paths, external compiler/link evidence. |
| EVID-01 | 21-01 | Original BIOS-free diagnostic with source/recipe/digest/rights metadata | ✓ SATISFIED | Manifest/source check, notice, no BIOS, local-only fixture path, source and ROM digests. |
| EVID-02 | 21-01, 21-02 | Independent guest and literal A/V evidence plus refusal/retry behavior | ✓ SATISFIED | Final receipt, raw bytes, semantic timing control, five refusal cases, canaries, clean-equivalent retries, and expectation mutation controls. |
| INT-01 | 21-02 | Four-dimension LibFuturo fit against actual API and consumer | ✓ SATISFIED | Bound four-section report and successful stale-digest/missing-dimension controls. |

No phase-mapped requirement is orphaned. The roadmap's phase-21 requirement list and the two plans cover all four IDs.

### Decision Coverage

No trackable decisions in `21-CONTEXT.md`.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|---|---:|---|---|---|
| `examples/installed-consumer/consumer.c` | 1406–1748 | `main` coordinates parsing, execution, assertions, publication, and cleanup | ⚠️ Warning | Carried in `21-REVIEW.md` as WR-01 and deferred in `21-REVIEW-DISPOSITION.md`: no incorrect result or inconsistent cleanup was found, and cleanup is centralized. No debt marker (`TBD`, `FIXME`, `XXX`) remains. Grep matches for `return NULL` are allocator/error-path handling, not stubs. |

### Human Verification Required

#### 1. Review the LibFuturo fit assessment

**Test:** Review whether each measured observation and public contract citation supports its fit or gap and the requested follow-up. Treat any later dependency or contract adoption as an explicit owner decision outside this phase.

**Expected:** The four fit comparisons and follow-ups are supported by the measured consumer proof and cited LibFuturo sources; this review does not approve adoption.

**Why human:** Whether the evidence justifies an integration recommendation is engineering judgment. The plan explicitly leaves this review to a human.

### Gaps Summary

No automated gap blocks the phase goal. The installed consumer, fixture policy/provenance, raw machine observations, refusal/retry evidence, and evidence-backed fit assessment are implemented and supported by the retained final checks. The workflow remains `human_needed` until the explicit fit-evidence review above is complete. Hardware qualification stays `unknown`; this verification makes no adoption, package qualification, publication, or Playstead integration claim.

---

_Verified: 2026-11-24T13:56:19Z_  
_Verifier: the agent (gsd-verifier)_
