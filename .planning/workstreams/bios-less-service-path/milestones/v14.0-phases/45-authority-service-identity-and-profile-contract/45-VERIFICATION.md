---
phase: 45-authority-service-identity-and-profile-contract
verified: 2026-12-09T07:04:45Z
status: passed
score: 13/13 must-haves verified
covered_files:
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-01-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-01-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-02-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-02-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-03-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-03-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-04-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-04-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-G4-DECISION.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-REVIEW-DISPOSITION.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-REVIEW.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-SWI-0B-IDENTITY.md"
  - ".planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-VALIDATION.md"
  - "CMakePresets.json"
  - "cmake/CheckContract.cmake"
  - "cmake/CheckHleServices.cmake"
  - "cmake/CheckProfile.cmake"
  - "contracts/hle-services.json"
  - "docs/evidence-contract.md"
  - "docs/profile-agb-hle.md"
  - "docs/profile-agb.md"
  - "docs/verify.md"
  - "profiles/agb-hle.json"
  - "runner/main.c"
  - "runner/result.c"
  - "runner/run.c"
  - "runner/run.h"
  - "tests/ci_gates.cmake"
  - "tests/core.cmake"
  - "tests/gates.cmake"
  - "tests/gates/hle_case.cmake"
  - "tests/gates/phase45_records.py"
  - "tests/gates/phase45_routing.cmake"
  - "tests/gates/profile_case.cmake"
  - "tests/gates/runner_case.cmake"
  - "tests/gates/test_phase45_records.py"
  - "tests/inventory/asan.txt"
  - "tests/inventory/ci.txt"
  - "tests/inventory/hygiene.txt"
  - "tests/runner_test.c"
covered_digest: "v4:sha256:34aaa743fc15943a698431faea402a1769e2223cb7b83226889769d66f577e4f"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 45: Authority, Service Identity, and Profile Contract Verification Report

**Phase Goal:** The owner's G4 authorization is recorded as a blocking-human decision record; SWI 0x0B identity is confirmed to its secondary-source basis; and a new opt-in `agb-hle` profile declares a closed, specification-based HLE provider registry while the existing `agb` v16 profile and its evidence remain unchanged, with `bios_provider` driven by the active profile.
**Verified:** 2026-12-09T07:04:45Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| #   | Truth   | Status     | Evidence       |
| --- | ------- | ---------- | -------------- |
| 1 | The owner's G4 S1 choice is captured in a tracked decision record naming the `cpuset` subset and the `agb-hle` profile, with `gate: G4`, `gate_class: blocking-human`, `decision: S1`, `status: authorized`, `decided_by: owner`, `decided_at: 2026-12-08` | ✓ VERIFIED | `45-G4-DECISION.md:1-9` carries exactly those keys; `tests/gates/phase45_records.py` asserts the ordered frontmatter and the S1 authorization, no-BIOS/no-private-content, ordering, and rights phrases; `gates.phase45.records.unit` passes |
| 2 | The G4 decision record commit is the first implementation-adjacent commit of the phase; no profile/runner/validator commit precedes it | ✓ VERIFIED | `git log --reverse 8fbfa0d~1..HEAD`: `9f7e3dd docs(phase-45): record G4 owner decision (S1)` is the first non-planning commit (only `8fbfa0d docs(45): create phase plan` precedes it); `git log -- 45-G4-DECISION.md` shows the single introducing commit |
| 3 | SWI 0x0B identity record: Thumb `DF0B` and ARM `SWI #0x0B0000` (`EF0B0000`) both resolve to `CpuSet`; ARM `SWI #0x0B` is explicitly not the same service; identity is `secondary-source-qualified` with the primary AGB System Call Reference recorded as unlocated | ✓ VERIFIED | `45-SWI-0B-IDENTITY.md:13-35` states each fact; frontmatter pins `swi_thumb: 0x0B`, `swi_arm: 0x0B0000`, `identity_basis: secondary-source-qualified`, `primary_source: unlocated`; the hermetic gate asserts all of it |
| 4 | A hermetic text gate asserts both records' required frontmatter and phrases and passes in CI, and red-turns on a mutated copy | ✓ VERIFIED | `python3 -B -m unittest test_phase45_records` → 19/19 OK (includes mutated-copy and forbidden-overstatement red-turn cases); `ctest -R '^gates\.phase45\.records\.(unit|routing)$'` → both Passed |
| 5 | A new opt-in `profiles/agb-hle.json` declares `bios_provider: "hle:cpuset"`, `hle.services: ["cpuset"]`, `profile_version: 1`, `contract_version: 16`, and clones the `agb` v16 policy sections | ✓ VERIFIED | Structural comparison of the two profiles: only `profile_version` (16→1) and `bios_provider` (`none`→`hle:cpuset`) differ among shared keys; extra keys are `contract_version` and `hle`; `id`/`machine` `agb`, `boot` `direct-start`, `cart.kind` `rom-only` |
| 6 | The closed registry authority `contracts/hle-services.json` (schema `gamebloke.hle-services/1`) is present with `cpuset` as its only `services[]` entry | ✓ VERIFIED | `contracts/hle-services.json:1-26`; `cmake -DSERVICES=… -P cmake/CheckHleServices.cmake` → `hle: ok (1 entries)`; pinned set `GBL_PIN_HLE_SERVICES cpuset` refuses any other name |
| 7 | `profiles/agb.json` remains byte-identical and `profile.lint` for `agb` still prints `ok (agb v16, ...)` | ✓ VERIFIED | `git diff --exit-code -- profiles/agb.json` empty; last commit touching it predates the phase; direct `CheckProfile.cmake` run → `profile: ok (agb v16, 11 timing constants, 13 unmodeled)`; `profile.lint` passes |
| 8 | The four policy-version minimum sites read `contract_version` with a fallback to `profile_version`, so `profile.lint.agb-hle` passes while `agb` v16 pins stay unchanged | ✓ VERIFIED | `cmake/CheckProfile.cmake:1114-1126` defines `gbl__profile_policy_version` (prefers `contract_version`, falls back); called at the CPU (≥5), IRQ (≥7), PPU (≥15), audio (≥16) sites (lines 1129, 1224, 1507, 1589); `profile.lint.agb-hle` → `ok (agb v1, …)` and `profile.lint` → `ok (agb v16, …)` |
| 9 | `CheckHleServices.cmake` enforces the registry schema and refuses a missing/unknown/duplicate/empty/empty-encoding `cpuset` entry with the `hle:` finding family | ✓ VERIFIED | `cmake/CheckHleServices.cmake` implements every documented reason code; `hle.lint`, `hle.pos.copy`, and eleven `hle.nc.*` controls all pass |
| 10 | `CheckProfile.cmake` gains `bad-hle-service`: `hle.services` must be non-empty, duplicate-free, an exact set match of the `hle:` names in `bios_provider`, with every name present in the registry; grammar failures keep `bad-bios-provider` | ✓ VERIFIED | Closure at `cmake/CheckProfile.cmake:3453-3531`, called only after a grammar-valid provider (`:3577-3581`); `profile.pos.agb_hle`, `profile.nc.bad_hle_service` (mismatch, duplicate, empty, unknown `cpusett`, removed services, services-without-provider, non-array/empty shape, doc-name mismatch, extra-name) pass |
| 11 | `gbl_bios_provider_valid` keeps its grammar forms unchanged and stays registry-unaware | ✓ VERIFIED | The five anchored regexes in `cmake/CheckContract.cmake:124-134` are unchanged; the function is not registry-aware; the comment update scopes name checking to profile time. Note: the review's WR-02 fix additionally added a 255-byte whole-value bound (see Observations) |
| 12 | The runner accepts an optional `--profile PATH`; with no flag the claim emits `"bios_provider":"none"` and existing pins/results stay byte-identical; every grammar-valid form passes through verbatim | ✓ VERIFIED | `runner/main.c:693` parses `--profile`, `runner/run.h:44-46` carries `profile_path`, `runner/result.c:1853-1857` emits the provider with a `none` fallback; manual runs returned `none`, `project-stub`, `hle:cpuset`, `hle:a,b`, `replacement:x@<40hex>`, `user-official@<64hex>` verbatim; `runner.unit`, `runner.result_contract`, `runner.relocation` pass |
| 13 | Unknown/malformed providers refuse with `REFUSED` + `bad-bios-provider` + `guest-not-executed`; a missing file refuses `profile-missing`; an unreadable/oversized file refuses `profile-unreadable`; and `machine`/`boot`/`cart` plus the nested `audio.profile`/`phase10.profile_version` observations stay fixed `agb`/`direct-start`/`rom-only`/`16` | ✓ VERIFIED | Manual CLI runs: malformed → `REFUSED`/`bad-bios-provider`/`guest-not-executed`/`refused-before-run`; missing → `profile-missing`; chmod-000 and >1 MiB → `profile-unreadable`, all `guest-not-executed`; `runner.profile.refusal` passes. `runner/result.c:1851-1858` writes fixed `machine`/`boot`/`cart`; `:1706` writes fixed `"profile":{"id":"agb","version":16}`; `runner/run.h:22` keeps `GBL_RUNNER_PROFILE_VERSION 16` |

**Score:** 13/13 truths verified (0 present, behavior-unverified)

### Required Artifacts

| Artifact | Expected    | Status | Details |
| -------- | ----------- | ------ | ------- |
| `45-G4-DECISION.md` | Owner G4 S1 authorization record | ✓ VERIFIED | 44 lines; locked frontmatter and body phrases; read by the hermetic gate |
| `45-SWI-0B-IDENTITY.md` | SWI 0x0B identity record | ✓ VERIFIED | Pinned identity facts, secondary-source label, unlocated primary source |
| `tests/gates/phase45_records.py` | Hermetic frontmatter/phrase validator | ✓ VERIFIED | 207 lines; parses ordered frontmatter, asserts phrases and forbidden overstatements |
| `tests/gates/test_phase45_records.py` | Hermetic gate unit tests | ✓ VERIFIED | 19 active unittest cases, including mutated-copy red-turn proofs |
| `contracts/hle-services.json` | Closed registry authority | ✓ VERIFIED | Schema `gamebloke.hle-services/1`; one `cpuset` entry with SWI/encodings/identity/parameters/guard/return/ceiling |
| `profiles/agb-hle.json` | Opt-in HLE profile | ✓ VERIFIED | `profile_version 1`, `contract_version 16`, `hle:cpuset`, `hle.services [cpuset]`, cloned v16 sections |
| `docs/profile-agb-hle.md` | Synchronized narrative | ✓ VERIFIED | Full 1,234-line narrative; doc-sync passes under `profile.lint.agb-hle` |
| `cmake/CheckHleServices.cmake` | Registry validator | ✓ VERIFIED | 230 lines; `gbl_hle_services_read`; full `hle:` reason-code family |
| `tests/gates/hle_case.cmake` | Registry controls | ✓ VERIFIED | `copy` positive plus one mutation per reason code |
| `tests/gates/profile_case.cmake` | Closure controls | ✓ VERIFIED | `agb_hle` positive and `bad_hle_service` variants with `-DHLE=` |
| `runner/run.h` | Options/result fields and bounds | ✓ VERIFIED | `profile_path`, `bios_provider[256]`, `GBL_RUNNER_MAX_PROFILE_BYTES`, capacity define |
| `runner/run.c` | Bounded reader + grammar mirror + refusal wiring | ✓ VERIFIED | Structural top-level scan, strictness rejections, refusal integration before ROM read |
| `runner/main.c` | `--profile PATH` CLI | ✓ VERIFIED | Usage, parse branch (rejects empty/duplicate), help line |
| `runner/result.c` | Profile-driven claim emission | ✓ VERIFIED | Emits `result->bios_provider` through `gbl_runner_json_string`, falls back to `none` |

### Key Link Verification

| From | To  | Via | Status | Details |
| ---- | --- | --- | ------ | ------- |
| `45-G4-DECISION.md` | `tests/gates/test_phase45_records.py` | `phase45_records.py` parses frontmatter and asserts decision/status/gate_class/decided_by/decided_at | WIRED | Gate passes on the real record and fails on a mutated copy |
| `45-SWI-0B-IDENTITY.md` | `tests/gates/test_phase45_records.py` | `phase45_records.py` asserts `DF0B`, `EF0B0000`, `CpuSet`, `secondary-source-qualified`, and the not-the-same-service statement | WIRED | Same gate; identity-specific assertions pass |
| `profiles/agb-hle.json` | `docs/profile-agb-hle.md` | `gbl__profile_doc_sync` compares profile sections against narrative tables | WIRED | `profile.lint.agb-hle` → `profile: ok (agb v1, …)` |
| `cmake/CheckProfile.cmake` | `profiles/agb-hle.json` | Four policy-version minimums read `contract_version` with fallback | WIRED | `gbl__profile_policy_version` at all four sites; agb-hle lint passes |
| `cmake/CheckProfile.cmake` | `cmake/CheckHleServices.cmake` | `include()` and `gbl_hle_services_read` resolve `hle.services` membership | WIRED | Script entry reads the registry once and passes names to the closure |
| `tests/gates/hle_case.cmake` | `cmake/CheckHleServices.cmake` | Mutated copies of the registry assert each `hle:` reason code | WIRED | 11 negative controls pass |
| `runner/main.c` | `runner/run.c` | `--profile` stores `options->profile_path`; `gbl_runner_execute` calls the reader before `gbl_runner_read_rom` | WIRED | Manual `--profile` runs report the provider; refusal occurs before execution |
| `runner/run.c` | `runner/result.c` | Validated provider stored in `result->bios_provider`; claim writer emits it | WIRED | `--profile profiles/agb-hle.json` → `"bios_provider":"hle:cpuset"` |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
| -------- | ------------- | ------ | ------------------ | ------ |
| `runner/result.c` claim writer | `result->bios_provider` | Caller-supplied profile file → `gbl_runner_read_profile` top-level extraction → grammar mirror → `memcpy` into the result | Yes — manual `--profile profiles/agb-hle.json` produced `"bios_provider":"hle:cpuset"`; no flag produced `"none"` | ✓ FLOWING |
| `profiles/agb-hle.json` | `bios_provider` / `hle.services` | Repo-authoritative profile JSON | Yes — read by `CheckProfile.cmake` and the runner | ✓ FLOWING |
| `contracts/hle-services.json` | `services[]` names | Repo-authoritative registry JSON | Yes — read by `CheckHleServices.cmake` and handed to the profile closure | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| No-flag claim stays `none` | `./build/ci/gamebloke-run --rom build/ci/generated/fixtures/owned-arm-pass.gba --cycles 0` | `"bios_provider":"none"` | ✓ PASS |
| Profile-driven claim | same, `--profile profiles/agb-hle.json` | `"bios_provider":"hle:cpuset"` | ✓ PASS |
| All grammar-valid forms verbatim | temp profiles: `none`, `project-stub`, `hle:cpuset`, `hle:a,b`, `replacement:x@<40hex>`, `user-official@<64hex>` | each emitted verbatim in `claim.bios_provider` | ✓ PASS |
| Malformed provider refused | `--profile` with `{"bios_provider":"hle:"}` (also `hle:a,,b`, `hle:a,`, `M0`, `NONE`) | `REFUSED`, `reason`/`refusal.code` `bad-bios-provider`, `guest-not-executed`, `refused-before-run` | ✓ PASS |
| Missing profile refused | `--profile /tmp/nope45.json` | `REFUSED`, `profile-missing`, `guest-not-executed`, `refused-before-run` | ✓ PASS |
| Unreadable profile refused | `chmod 000` file | `REFUSED`, `profile-unreadable`, `guest-not-executed`, `refused-before-run` | ✓ PASS |
| Oversized profile refused | > 1 MiB file | `REFUSED`, `profile-unreadable`, `guest-not-executed` | ✓ PASS |
| Registry validator | `cmake -DSERVICES=contracts/hle-services.json -P cmake/CheckHleServices.cmake` | `hle: ok (1 entries)`, exit 0 | ✓ PASS |
| Profile validators | direct `CheckProfile.cmake` on both profiles (agb-hle with `-DHLE=`) | `profile: ok (agb v1, …)` and `profile: ok (agb v16, …)`, exit 0 | ✓ PASS |
| Records gate | `python3 -B -m unittest -v test_phase45_records` | 19/19 OK | ✓ PASS |
| Targeted phase selector | `ctest --test-dir build/ci -R '^(gates\.phase45|profile\.|hle\.|runner\.profile|result\.pos\.bios_provider_forms|runner\.unit|runner\.result_contract|runner\.relocation)'` | 72/72 passed (2 skipped by design: `runner.relocation_admitted`, `diagnostics.execute`) | ✓ PASS |

### Probe Execution

None. The phase declares no probes, and no conventional `scripts/*/tests/probe-*.sh` probes exist in the repository; the phase's verification is CTest/CMake-validator/unittest based, all exercised above.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ---------- | ----------- | ------ | -------- |
| HLE-01 | 45-01 | Tracked decision record captures the owner's G4 choice to authorize authored HLE for the named `cpuset` subset and the `agb-hle` profile, with no Nintendo BIOS bytes, no BIOS file, and no public-CI use of private content | ✓ SATISFIED | `45-G4-DECISION.md` + `45-SWI-0B-IDENTITY.md`, both asserted by `gates.phase45.records.unit`; commit ordering proves no implementation preceded the decision; changed files are text only (no binary additions) |
| HLE-02 | 45-02, 45-03 | A new opt-in `agb-hle` profile declares the HLE provider and a closed service registry; the existing `agb` v16 profile, its pins, and its no-BIOS evidence remain unchanged | ✓ SATISFIED | `profiles/agb-hle.json`, `contracts/hle-services.json`, `docs/profile-agb-hle.md`; `profile.lint.agb-hle` passes; `profiles/agb.json` byte-identical; `profile.lint` still `ok (agb v16, …)`; registry/evidence files untouched |
| HLE-03 | 45-04 | The runner and result contract report `bios_provider` from the active profile instead of a hardcoded `none`; unknown or malformed providers are refused with a stable result | ✓ SATISFIED | `--profile` reader + claim emission; refusal matrix (`bad-bios-provider`, `profile-missing`, `profile-unreadable`, all `guest-not-executed`); no-flag output byte-identical; `runner.profile`, `runner.profile.refusal`, `runner.result_contract`, `runner.relocation`, `result.pos.bios_provider_forms` pass |

No orphaned requirements: `REQUIREMENTS.md` maps exactly HLE-01, HLE-02, HLE-03 to Phase 45; HLE-04–HLE-10 map to Phases 46–49 and are out of scope here.

### Decision Coverage

Skipped — `check.decision-coverage-verify` reported `skipped: true, reason: "no trackable decisions"` (CONTEXT.md has no trackable `<decisions>` entries in the expected form). No counts reported.

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|-----------|-----------|--------|---------|----------|-----------------|---------|
| `tests/gates/test_phase45_records.py` | HLE-01 | 19 | 0 | No | Value/behavioral (exact frontmatter values, pinned phrases, mutated-copy red-turn) | ✓ PASS |
| `tests/gates/hle_case.cmake` | HLE-02 | 12 cases | 0 | No | Behavioral (exit code + stable reason code per mutation) | ✓ PASS |
| `tests/gates/profile_case.cmake` (`agb_hle`, `bad_hle_service`) | HLE-02 | 2 branches | 0 | No | Behavioral (positive pass + per-boundary `bad-hle-service`) | ✓ PASS |
| `tests/gates/runner_case.cmake` (`profile`, `profile_refusal`) | HLE-03 | 2 cases | 0 | No | Behavioral (claim field values, refusal code/postcondition, usage errors) | ✓ PASS |
| `tests/runner_test.c` (profile matrix) | HLE-03 | 42-case suite | 0 | No | Behavioral (in-process result JSON) | ✓ PASS |

**Disabled tests on requirements:** 0 → no blocker.
**Circular patterns detected:** 0 → no blocker. The record gate's expected values are pinned constants, not values generated by the system under test; the profile/registry controls mutate independent copies.
**Insufficient assertions:** 0.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| — | — | No `TBD`/`FIXME`/`XXX` debt markers in implementation files | — | The only `TBD` matches are roadmap `**Plans**: TBD` placeholders for Phases 46–49 (tracked future work), not implementation debt |
| — | — | No stubs, empty implementations, or hardcoded empty data in the new validators/reader/writer | — | All checked artifacts are substantive and wired |
| `cmake/CheckHleServices.cmake` | 108-127 | Evidence-ceiling equivalence rule can be laundered by non-`and` coordination (WR-01) | ⚠️ WARNING (open review finding) | Gate-effectiveness edge case only; the real registry's `evidence_ceiling` passes and the committed `hle.nc.bad_evidence_ceiling` controls pass. Does not contradict an HLE requirement or a must-have truth. Recorded in `45-REVIEW-DISPOSITION.md` as open |
| `cmake/CheckProfile.cmake` | 3242-3259 | `doc-hle-mismatch` bounds only the pinned sentence (IN-01) | ℹ️ INFO (open review finding) | Robustness note; the committed narrative passes |
| `runner/run.c` | 557-560, 972 | Structural skip accepts invalid escapes in ignored values (IN-02) | ℹ️ INFO (open review finding) | Benign superset; provider values and refusals are strict |
| `tests/gates/runner_case.cmake` | 575-599 | No runner-side negative control for the 256-byte provider bound (IN-03) | ℹ️ INFO (open review finding) | Behavior correct; CMake side proves the bound |
| `cmake/CheckProfile.cmake` | 3489-3491 | Non-string `hle.services` entry reports `empty` rather than a type error (IN-04) | ℹ️ INFO (open review finding) | Diagnostic wording only |

No blockers. The five open review findings are reported honestly and do not contradict a phase requirement or must-have.

### Human Verification Required

N/A — infrastructure/contract phase with no user-facing elements. All five roadmap success criteria and all plan must-have truths were verified programmatically (CTest, direct CMake validator runs, unittest, and direct runner CLI invocations). No truth was left behavior-unverified.

### Observations

- **Plan 03 truth 4 wording vs implementation:** the plan said "only the comment is updated" for `gbl_bios_provider_valid`. The review's WR-02 fix additionally added a 255-byte whole-value bound to the function body (`cmake/CheckContract.cmake:135-140`). The five anchored regexes and the registry-unaware property are unchanged, and the bound only rejects values beyond the runner's 256-byte buffer capacity — it narrows the language in the same direction as the runner, preserving the plan's parity prohibition. This is an intentional, documented review fix, not a phase-goal failure.
- `tests/gates/phase45_routing.cmake` and the `gates.phase45.records.routing` hygiene control were added by the CR-01 review fix (not in the original plan) to prove the record gate still runs on `.planning`-only pull requests. It passes.
- `profiles/agb.json` is byte-identical to its pre-phase content; no binary files were added by the phase.

### Gaps Summary

None. All 13 observable truths are verified, all 14 required artifacts are present/substantive/wired, all 8 key links are wired, the `bios_provider` data flow is real end-to-end, and all three phase requirements (HLE-01, HLE-02, HLE-03) are satisfied. The open code-review findings are non-blocking warnings/info and are recorded above.

---

_Verified: 2026-12-09T07:04:45Z_
_Verifier: Claude (gsd-verifier)_
