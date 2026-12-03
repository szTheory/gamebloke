---
phase: 33-targeted-external-test-decision
verified: 2026-12-03T03:52:16Z
status: passed
score: "4/4 plan truths; 3/3 roadmap success criteria verified"
covered_files:
  - .planning/research/v10-open-gba-compatibility/TEST-SUITES.md
  - .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json
  - .planning/workstreams/oss-compatibility-ladder/phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json
  - .planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-01-PLAN.md
  - .planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-01-SUMMARY.md
  - .planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-EXTERNAL-TEST-DECISION.json
  - .planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-VALIDATION.md
  - docs/jsmolka-source-audit.md
  - docs/profile-agb.md
  - profiles/agb.json
  - registry/disputes.json
  - tests/bus_test.c
  - tests/cpu_test.c
  - tests/determinism_test.c
  - tests/fixtures/jsmolka-NOTICE.md
  - tests/inventory/ci.txt
covered_digest: "v4:sha256:6a180d79e8e6661249d8558d734c1c80f85ad336c28c8b7cb56ee2d2ca5b2541"
overrides_applied: 0
behavior_unverified: 0
decision_coverage:
  honored: 0
  total: 0
  not_honored: []
post_verification_closeout: complete
---

# Phase 33: Targeted External Test Decision Verification

**Phase goal:** A developer can trace one narrowly selected external regression check to a named gap in existing evidence, or see why the ladder adds no external case.

**Status:** Passed. The no-case decision and all three roadmap criteria are verified, and the post-verification handoff is complete: orchestrator closeout commit `eb8a9cc` updated the tracking records, and Phase 34 consumed the Phase 33 evidence.

## Goal Achievement

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | The decision identifies a distinct behavior worth reconsidering, compares it with current evidence, and shows why no case currently qualifies. | VERIFIED | The receipt describes the possible ARM LDM/Timer0 cartridge-boundary signal, then records the admission and result blockers. Local CPU block-transfer tests, WAITCNT boundary quotes, and synthetic DMA boundary integration are named with their distinct limits. |
| 2 | Each considered case has source-pinned evidence, a disposition, blockers, and reopening evidence under the locked profile. | VERIFIED | All three NBA cases are bound to `fbc99140e06f083c0a47612467cfbb02470e56dc`; the three secondary candidates carry pinned revisions. The fields and source references are present and the cited source claims were checked. |
| 3 | The no-case result records zero new fixture passes and CI cases, with candidate runtime observations and costs unmeasured. | VERIFIED | The receipt has no selected case, `fixture_passes: 0`, `new_recurring_cases: 0`, `ci_registered: false`, null observations and null candidate timings. Phase 31 comparison timings are copied from its receipt and kept separate from unmeasured marginal and hosted costs. |
| 4 | The verified decision is linked from ROADMAP/STATE and handed off for Phase 34. | VERIFIED | ROADMAP links the no-case decision and independent verification in the completed Phase 33 outcome; STATE links both as well. REQUIREMENTS marks OSS-01 complete. The final summary records orchestrator closeout commit `eb8a9cc` and says Phase 34 consumed the receipt and deferrals. `state.json` and STATE show all four phases complete, with the v10.0 milestone audit next. |

**Score:** 4/4 plan truths and 3/3 roadmap success criteria verified.

### Roadmap Success Criteria

1. **Satisfied:** `bus/128kb-boundary` is named as a possible LDM/Timer0 integration gap. The local bus, CPU, and DMA evidence is described without overstating it. All candidate-specific startup, BIOS/SWI, save/device, source/package, generated header/logo, and expected-result questions are represented in the case records.
2. **Conditional route not triggered:** No candidate clears admission and result gates, so there is no candidate route, semantic outcome, negative control, or cost to reproduce. The no-case branch does not claim those observations exist.
3. **Satisfied:** Specific blockers and reopen evidence are recorded; the no-case accounting remains at zero passes and zero new recurring cases.

## Source and Local Evidence Review

### NBA candidates

| Case | Verification | Disposition |
|---|---|---|
| `bus/128kb-boundary` | At the pinned source URL, `main.c` measures Timer0 around an IWRAM ARM `ldmia` and DMA increment/decrement reads, then submits hard-coded values to `test_expect`. The shared helper prints PASS/FAIL text using `printf`; it exposes no structured semantic result or candidate negative control. Its Makefile requires `DEVKITARM`, includes `gba_rules`, links `-lmm -lgba`, and compiles the shared helper. The source contains `consoleDemoInit()` but does not establish the complete transitive startup/profile path. The BSD-3-Clause source license is declared; no built package or header/logo was inspected, and no output-rights conclusion follows. | Deferred at `admission-and-result`; the potentially distinct LDM/Timer0 signal is retained as a hypothesis. Independent provenance of expected counts, exact profile fit, complete pinned build identity, package/output rights, machine-readable result, and meaningful control are missing. |
| `ppu/dispcnt-latch` | The pinned source changes display bits from an HBlank callback and calls `VBlankIntrWait()`. The cited libgba `master` header maps that API to `SystemCall(5)` at lines 838–840; the dependency is not pinned by the case Makefile. The README's expected image is visual output. `ppu.latch` already covers writes around the sampled row boundary. | Excluded at `profile-admission`: BIOS/SWI path conflicts with BIOS-none. The current profile is unchanged. |
| `dma/latch` | The pinned source asserts per-channel latch values and halfword replication in its own test expectations. Gamebloke already has `dma.latch`; `registry/disputes.json` marks `disp-dma-latch` open and says the upstream expected-value provenance is unknown. Its Makefile also depends on the unpinned devkitARM/libgba/libmm/shared-helper path. | Excluded at `distinct-value-and-provenance`; adopting the expected values would select a side of the unresolved dispute without an independent oracle or distinct signal. |

The upstream files were read as text from their exact pinned HTTPS paths to stdout. No candidate source tree, ROM, binary, generated output, or asset was saved locally. The Codeberg license declares BSD-3-Clause; that source license does not establish the exact generated package, transitive-library notices, Nintendo-logo/header status, or permitted use of an uninspected output. A digest would establish identity only.

### Possible LDM/Timer0 gap and adjacent Gamebloke tests

- `profiles/agb.json:3-9` is profile version 16, `id`/machine `agb`, `direct-start`, BIOS provider `none`, and `rom-only`. The Phase 31 receipt adds `save: none` and `peripherals: none`; the Phase 32 receipt agrees. No profile field was changed by this decision.
- `tests/inventory/ci.txt:42` contains `bus.waitcnt.boundary`. `tests/bus_test.c:10970-11050` quotes reads before, at, and after 128-KiB thresholds across three Game Pak windows and widths, but this is a local bus timing-component check, not an LDM guest execution.
- `docs/profile-agb.md` labels the 128-KiB WAITCNT transition secondary/community evidence and its hardware qualification `UNKNOWN`; prefetch execution is unmodeled. This keeps the existing component value from becoming an independent hardware oracle.
- `tests/inventory/ci.txt:109-112` contains ARM block-transfer CPU groups. `tests/cpu_test.c:2703-2880` tests LDM/STM register, address, writeback, and timing behavior using the local test machine and IWRAM addresses; it does not combine ARM LDM execution with Timer0 at the cartridge boundary.
- `tests/determinism_test.c:1517-1570, 4417-4447` exercises a synthetic DMA transition across `0x08020000`. Its own output labels the boundary provenance as `GBATEK-3.06`, `hardware=UNKNOWN`, and `prefetch=unmodeled`; it does not establish physical hardware behavior or the proposed LDM/Timer0 combination.
- `tests/inventory/ci.txt:935` contains `dma.latch`; `tests/inventory/ci.txt:1124` contains `ppu.latch`. They support local named behavior, not admission of the external guest paths.

Therefore the possible integration gap is real as an **uncovered evidence combination**, not an observed Gamebloke failure. It is insufficient to promote the candidate because its startup/profile, oracle provenance, semantic result/control, output rights, and cost are unresolved. The no-case conclusion is bounded to today's admission rules and does not declare the candidate incompatible.

### Secondary candidates and prior deferrals

| Candidate | Independent check | Disposition upheld |
|---|---|---|
| `jsmolka/gba-tests` at `a7113b67e63f83a9b321696ddd7042ccfad6c881` | The local source audit and gate identify existing ARM, Thumb, and memory derivatives, with the upstream BIOS suite metadata-only. The pinned `lib/header.asm` labels Nintendo logo bytes; the MIT source license does not itself establish a logo/ROM redistribution grant. The audit records ARM test 234 (`CMP` with `Rd=PC`) and Thumb memory test 227 (empty LDM list) as current-policy UNPREDICTABLE stops, not passes. These fixtures remain local-only and outside hosted CI. | Excluded as duplicate local coverage; no clean full-suite result is claimed. |
| `mgba-emu/suite` at `e6942030d25ffe3ba76c72b73a86da073ec857cc` | Pinned `src/main.c` declares `SRAM_V123`, calls `VBlankIntrWait()` in the shared UI and uses interactive suite selection. The pinned Makefile builds `src` and `src/tests` and runs `gbafix`. `src/bios-math.c` dynamically constructs SWI instructions. The selected-case save path remains unverified. | Excluded as a broad shared image incompatible with BIOS-none and unresolved under save-none; no deterministic case/result adapter is present. |
| `mechanize-work/gba-eval` at `e39dc39598968a972ccd173e5c216c3bd6ca6da8` | The pinned README describes grading a WebAssembly candidate against Mesen2. `corpus/testcases.json` has 27 rows and 18 ROM names; `LEGAL.md` makes ROM rights per-file and identifies the Mesen2 reference as GPL-3.0-only. This is a broad differential benchmark and does not independently establish hardware truth. | Excluded for harness/scope mismatch; per-ROM rights and marginal cost for one eligible Gamebloke case are unresolved. |

Phase 32's `32-HOMEBREW-DECISION.json` still records Solar Guard and Ghost Capture as deferred, `fixture_passes: 0`, and `ci_registered: false`; Phase 33 carries those dispositions forward without retesting. Solar Guard retains unresolved sample terms/notices, build inputs, and profile/startup evidence. Ghost Capture's framework can read and clear/write SRAM before game selection, conflicting with `save=none`; deterministic single-game startup and package evidence remain unresolved.

## Artifact and Link Checks

| Artifact or link | Status | Evidence |
|---|---|---|
| `33-EXTERNAL-TEST-DECISION.json` | VERIFIED | Exists, parses, contains source-pinned primary/secondary cases, exact profile, explicit unknowns, blockers, reopen conditions, and no-case accounting. The in-memory validator reads Phase 31/32 receipts and local profile/inventory values. |
| `33-VALIDATION.md` | VERIFIED | Exists and records the document check, negative-control meaning, and protected-scope evidence. Its check was independently rerun below. |
| `33-VERIFICATION.md` | VERIFIED | This independent report. |
| Decision → local inventory and current bus/CPU/DMA evidence | WIRED | Candidate receipt names `bus.waitcnt.boundary`, `ppu.latch`, `dma.latch`, and CPU block-transfer tests; all named comparators exist at the cited local anchors. |
| Decision → Phase 31 route evidence | WIRED | Profile, `patched-input-to-video-replay` ceiling, absent semantic witness, and local timing fields match `31-RKANOID-RESULT.json`. |
| ROADMAP/STATE → verified decision | WIRED | Current ROADMAP outcome links the decision and verification; STATE links both. OSS-01 is Complete, Phase 33 is complete, and Phase 34 consumed this handoff. |

Data-flow tracing is not applicable: these are static decision and validation documents, not rendered runtime data. No implementation artifact was changed, no candidate was admitted, and no behavioral route exists to spot-check.

## Documentary Validation

| Check | Result | What it proves |
|---|---|---|
| Receipt and linked-evidence validator from `33-01-PLAN.md` | PASS | Exact profile and Phase 31/32 receipt bindings, candidate identities/dispositions, source refs, comparison names, zero pass/CI counts, null observations/candidate timings, and unmeasured marginal/hosted costs agree. |
| Fabricated-pass negative control | PASS | A copied receipt mutated in memory to `fixture_passes: 1` is rejected by the no-case accounting assertions. This verifies documentary accounting only; it is not a guest negative control. |
| Decision-coverage gate | SKIPPED | OpenGSD returned `skipped: true`, `reason: no trackable decisions`, `total: 0`, `honored: 0`, with message “No trackable decisions in CONTEXT.md.” |
| Scoped planning `git diff --check` | PASS | No whitespace errors were emitted for the workstream planning files and Phase 33 directory. |
| Protected-scope fingerprint | PASS | Independent pre-report and post-report calculations and the current final recheck all returned `d55f38e3d80397f8eff0202087063bf7cae5940c`, matching the orchestrator baseline recorded in `33-VALIDATION.md`. It excludes `.planning/` and ignored `private/`; existing user edits in the protected tree remain unchanged relative to that baseline. |
| Emulator tests, candidate build/run, CI, GUI, owner ROM/BIOS/save access | NOT RUN | These are explicitly outside this documentary verification assignment. No owner files were inspected. |

The test-quality audit has no requirement-linked code test to assess. The one-off Python validator is a documentary assertion check; its negative control must not be described as a candidate guest control. No probe is declared for this documentation-only no-case phase. No debt markers or stub implementations were found in the Phase 33 decision, validation, and summary artifacts.

## Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| OSS-01 | SATISFIED | The no-case branch records a possible named gap, its current evidence overlap and limits, explicit blockers, reopening evidence, and zero passes/registrations. REQUIREMENTS marks OSS-01 complete and its traceability row says Complete; summary frontmatter records `coverage.verification.status: pass` and the final closeout commit. |

## Human Verification

None required for the documentary no-case outcome. Rights, output identity, full startup/profile fit, expected-value provenance, and candidate behavior remain unresolved for the excluded candidates; the decision preserves them as admission blockers and does not claim those matters are cleared.

## Conclusion

The Phase 33 decision meets OSS-01's no-case branch. No candidate currently clears the locked `agb` v16 direct-start / BIOS-none / ROM-only / save-none / peripheral-none admission and result gates. The potential LDM/Timer0 boundary combination remains an explicit future lead, not a measured failure or hardware result. Fixture passes and new recurring cases remain zero, and candidate observations and costs remain null/unmeasured.

The post-verification bookkeeping is complete. Commit `eb8a9cc` links this decision and verification from ROADMAP/STATE, marks OSS-01 and Phase 33 complete, and advances the workstream. Phase 34 consumed the evidence in its ladder assessment; current state records all four phases complete and the milestone audit next. No candidate execution or new runtime evidence is implied by that handoff.

---

_Verified: 2026-12-03T03:52:16Z_
_Verifier: gsd-verifier_
