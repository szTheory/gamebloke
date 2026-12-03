# Phase 31: Modern rkanoid Route - Research

**Researched:** 2026-12-02
**Domain:** Fixture admission and headless GBA guest evidence
**Confidence:** MEDIUM

<user_constraints>
## User Constraints (from CONTEXT.md)

### Phase Boundary

Finish the pinned modern rkanoid route so a developer can reproduce and interpret its result. Enforce the fixture's admission record before recurring CI uses the image, report the bounded guest input and valid-frame/replay observations, state whether a title-menu-to-gameplay witness exists without changing the substantive route, and decide recurring CI disposition using distinct regression value and measured cost. The profile remains `agb`, direct-start, BIOS-none, ROM-only. No commercial content, BIOS, save access, RetroArch GUI, or broad compatibility claim enters this phase.

### Locked Decisions

- Use only the modern `@rkanoid/current-modern` source scope at the roadmap-pinned source revision, the exact fast-start patch, and the locked xPack toolchain. Keep generated assets separate from the repository's archival ROMs.
- Bind the recurring test to a complete matching fixture admission row, including source scope and revision, patch/build identity, artifact digest, license and notices, permitted use, BIOS mode, and save/peripheral behavior. Missing or changed evidence must refuse use before fixture source/build/run work starts.
- Run from fresh state under the existing `agb` direct-start, BIOS-none, ROM-only profile. Do not add BIOS, save-file, physical-device, or host-presentation dependencies.
- Preserve the bounded timed input route, valid-frame checks, raw-frame digest, identical-input replay comparison, and changed-input negative control.
- Report a semantic title-menu-to-gameplay witness only when it can be observed without changing the substantive guest route and has a negative control that distinguishes the transition. Otherwise report the witness as absent and limit the result to input-to-video and replay evidence for the patched build.
- State that original startup timing and audio correctness remain unestablished when no semantic witness is available. A valid non-black frame or changed frame digest alone is not proof of gameplay progress or broad compatibility.
- Evaluate the existing recurring CI placement against the enforced admission check, distinct failure class, negative control, and measured added cost. Do not broaden the route to more CI lanes without a distinct regression reason.
- Record any refusal or prerequisite failure with the checks that did not run and zero route passes.

### the agent's Discretion

- Choose the smallest code and documentation changes that meet the approved admission, evidence, and cost criteria.
- Use the repository's existing CMake/CTest registration, inventory, and fixture-validation patterns where they provide the needed gate.

### Deferred Ideas (OUT OF SCOPE)

BIOS boot or replacement BIOS work, save support, commercial ROM testing, RetroArch GUI testing, hardware qualification, and a claim about the size of the commercial compatibility gap remain outside this phase.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| FIX-01 | Each fixture used in recurring CI is bound to an immutable source revision, exact source scope, build recipe and toolchain, generated artifact digest, license and notices, permitted use, BIOS mode, and save or peripheral behavior; missing or mismatched admission evidence refuses use. | Add a route-specific pre-use check matching manifest evidence to the actual source, patch, toolchain lock, artifact, rights, profile, and save/peripheral behavior. |
| FIX-02 | Every admitted homebrew or test-ROM route runs under an exact named profile with fresh state, bounded deterministic input, explicit guest progress or stop reason, and byte-level outputs where applicable. The result distinguishes repeatability from semantic correctness and states its evidence ceiling. | Report bounded input, stop/witness, valid frame/raw digest, replay and changed-input comparison, and evidence ceiling separately. |
| HOME-01 | The existing pinned modern rkanoid route is source-built and remains a BIOS-none, direct-start, ROM-only test. Its report records input, guest progress or the absence of a progress witness, valid-frame status, deterministic replay, and the exact build identity. | Preserve the existing source-build and three-run route; report the witness as absent unless a source-grounded observer with a distinguishing control qualifies. |
</phase_requirements>

## Summary

At research time, the route fetched the pinned modern source subdirectory, applied the exact patch, built with the locked xPack compiler, and ran identical input twice plus a no-Right control. This was the baseline for the admission and evidence plan, not the final intake design. [VERIFIED: initial route state recorded in this phase's implementation history]

The admission gap was route-specific equality and completeness. The implementation binds the manifest row to route pins, then uses a lock of 84 permitted source files rather than a Git checkout or pack. Each path, mode, size and Git blob ID is checked before materialization. Offline tests cover excluded/out-of-scope paths, identity/size/content errors, redirects, oversized responses, timeout and cancellation. [VERIFIED: tests/fixtures/rkanoid-modern-source.lock; tests/gates/rkanoid_import.py; tests/gates/rkanoid_source_case.py; tests/gates/rkanoid_supervise_case.py]

The title-menu-to-gameplay witness remains absent. The three fresh BIOS-none runs produce valid frames at the same PPU boundary; replay is equal and no-Right differs. This proves only patched input-to-video/replay. Original startup timing, audio correctness and broad compatibility remain unestablished. [VERIFIED: 31-RKANOID-RESULT.json]

**Disposition:** Retain only the existing ARM diagnostics registration. The final local workflow after the JSON-boolean fix passed 553 tests and the inventory post check; measured workflow wall time was 114.87 s. The source-build plus valid-frame/replay/change-input combination is distinct from project-owned diagnostic guests. The route and control tests cost 18.2752 s and 5.406 s in the full-run JUnit; these are per-test times, not marginal wall-time attribution. Hosted cost remains unmeasured. Do not add a lane or claim commercial compatibility. [VERIFIED: 31-RKANOID-RESULT.json]

## Project Constraints (from AGENTS.md)

- Use current state/bootstrap guidance and installed OpenGSD workflows for planning artifacts. [VERIFIED: AGENTS.md:5-7]
- Keep deterministic machine behavior separate from host services; keep dependencies small and use one canonical machine with small adapters. [VERIFIED: AGENTS.md:17-32]
- Record fixture source/revision/recipe/digest/license/notices/BIOS/permitted use; a hash is identity, not rights. Bound compatibility claims to exact profile and evidence. [VERIFIED: AGENTS.md:33-41]
- Keep decisions, observations, measurements, inferences, recommendations, and unknowns distinct; do not repeat generic research. [VERIFIED: AGENTS.md:54-84]
- Preserve rights, publication, physical qualification, and subjective judgment as human gates; automate machine-checkable behavior. [VERIFIED: AGENTS.md:86-91,106-115]
- Separate guest progress/stop, timed input, valid frame, audio, and host presentation; require meaningful negative controls and measure recurring CI cost. [VERIFIED: AGENTS.md:93-102,112-142]
- Treat fixture inputs as untrusted/rights-bearing; document refusal behavior; local ROM/BIOS permissions do not authorize public CI, commit, upload, or redistribution. This phase excludes local owner content. [VERIFIED: AGENTS.md:159-207]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Fixture admission | CI/build harness | Manifest | Preflight must reject incomplete or mismatched evidence before source work. |
| Guest run and observations | Headless runner / machine core | CTest | Runner executes bounded deterministic cases; CTest compares results. |
| Raw frame checks | CTest | Headless runner | Gate checks emitted bytes, length, and digest. |
| CI disposition/cost | CI workflow | Phase record | Existing ARM lane supplies recurring result and measured cost. |

## Standard Stack

| Component | Version | Purpose |
|-----------|---------|---------|
| CMake / CTest | Project floor 3.25; local host 4.4.3 | Manifest, build index, test registration and gate |
| gamebloke-run | Current build | Bounded guest execution and result JSON/raw video |
| xPack GNU Arm Embedded GCC | 15.2.1-1.1 | Source-build compiler |
| Python 3, make, patch | Host tools | Pinned raw-file import, upstream build, and patch |

The manifest row literally has `"identity":"xPack GNU Arm Embedded GCC 15.2.1-1.1; host-specific archive SHA-256 pins in toolchain/arm-none-eabi.lock"` and `"sha256":null`; the lock has separate darwin-arm64 and linux-x64 archive digests. Use that existing host-specific lock as toolchain authority. [VERIFIED: CMakeLists.txt:1; tests/fixtures/manifest.json:726; toolchain/arm-none-eabi.lock:1-4]

No npm, PyPI, or crates package is introduced. [VERIFIED: tests/gates/homebrew_rkanoid.cmake:44-53; toolchain/arm-none-eabi.lock:1-4]

## Architecture Patterns

### System Architecture Diagram

~~~mermaid
flowchart LR
  CI[Existing ARM diagnostics job] --> BUILD[CMake manifest index]
  BUILD --> ADMIT[Route-specific row-to-pin check]
  ADMIT -->|valid| IMPORT[Import 84 locked raw files]
  ADMIT -->|invalid| REFUSE[Named refusal; no import/build/run; zero passes]
  IMPORT --> PATCH[Verify/apply patch]
  PATCH --> MAKE[Checks/build with locked toolchain]
  MAKE --> HASH[Verify generated image]
  HASH --> RUN[Three fresh bounded invocations]
  RUN --> REPORT[Input, stop/witness, frame and replay evidence]
  REPORT --> COST[Measure ARM lane and decide disposition]
~~~

The route-specific admission check binds the selected row to the route's active pins before source import. The importer then restricts acquisition to the reviewed modern build inputs. [VERIFIED: tests/gates/homebrew_rkanoid.cmake; tests/gates/rkanoid_import.py; tests/fixtures/rkanoid-modern-source.lock]

### Recommended Structure

Keep work in the existing manifest, cmake/CheckManifest.cmake if shared validation grows, tests/gates/homebrew_rkanoid.cmake, and diagnostics-arm inventory if registration changes. [VERIFIED: 31-CONTEXT.md:39-52; CMakeLists.txt:710-719; tests/inventory/diagnostics-arm.txt:551]

### Pattern: Fail Closed Before Use

Select the fixture row, validate required values against active source/build pins, and refuse before source/patch/image work. Put the check inside the recurring route, not only in a separate manifest.lint lane. Mutate a disposable row in the negative control and assert the named refusal and that source/build/run did not start. [VERIFIED: cmake/CheckManifest.cmake:19-42; tests/gates/homebrew_rkanoid.cmake:24-116; tests/gates.cmake:196-208; CITED: 31-CONTEXT.md:26-32]

### Pattern: Separate Observations

Report profile/input, TIMEOUT and cycle-budget, semantic state, valid frame/raw digest, replay equality, and changed-input comparison separately. Current exact values include frame_budget 6096200 and 76800-byte output. A timeout is a bounded stop, not semantic progress. [VERIFIED: tests/gates/homebrew_rkanoid.cmake:17-20,185-255,274-287]

## Don't Hand-Roll

| Problem | Use Instead | Why |
|---------|-------------|-----|
| Manifest JSON parsing | Existing CMake string(JSON) and manifest reader | Existing code validates schema and named fields. |
| Fixture integrity | Manifest artifact digest plus route byte hash | Identity alone does not establish rights or admission. |
| Semantic gameplay proof | Mailbox/register observer only if source-grounded and controlled; else report absent | Frame hashes prove repeatability, not guest-state correctness. |
| CTest inventory | Existing gbl_add_test and literal inventory | Keeps test registration and lane selection aligned. |

CMake 3.25 documents string(JSON) GET/TYPE/LENGTH and ERROR_VARIABLE for named JSON lookup failures. [CITED: https://cmake.org/cmake/help/v3.25/command/string.html#json; VERIFIED: cmake/CheckManifest.cmake:160-176,442-580]

## Common Pitfalls

- **Manifest syntax mistaken for admission:** the row recipe is free text while route constants are separate. Add row-to-pin equality before source work. [VERIFIED: tests/fixtures/manifest.json:726; tests/gates/homebrew_rkanoid.cmake:12-18]
- **Input-to-video called gameplay:** current gate expects semantic state absent; non-black or changed frame is not a transition witness. [VERIFIED: tests/gates/homebrew_rkanoid.cmake:217-218,246-257,282-292; 31-CONTEXT.md:21-24]
- **Timeout treated as measured cost:** route test timeout is 180 seconds; ARM job limits are 6/10 minutes, not actual durations. Capture JUnit and full-lane critical path; add no lane absent a distinct regression reason. [VERIFIED: CMakeLists.txt:713-719; CMakePresets.json:172-188; .github/workflows/ci.yml:153-199]
- **Hash treated as rights:** fixture identity and usage authority are separate. [VERIFIED: AGENTS.md:33-41]

## Code Examples

Existing CTest registration pattern; retain its current test name and labels:

~~~cmake
gbl_add_test(
  NAME homebrew.rkanoid.gameplay
  LABELS core game guest homebrew integration
)
~~~

The excerpt uses current registration values; the full registration calls tests/gates/homebrew_rkanoid.cmake and applies timeout 180. [VERIFIED: CMakeLists.txt:712-719]

The manifest row's exact current values include `"id":"rkanoid-fast-smoke"`, `"commit":"b61cb1e8d6646789c833522a7d3d64adda27581a"`, `"spdx":"MIT"`, `"bios_requirement":"none"`, and `"permitted_use":["public-ci","local-only"]`. Its source scope, save behavior, and peripheral behavior are not separate typed fields; scope/patch details appear in build.recipe. [VERIFIED: tests/fixtures/manifest.json:726; cmake/CheckManifest.cmake:19-42]

## Resolved Planning Decisions and Execution Conditions

These were research uncertainties, not reasons to invent evidence or block a bounded plan. Execution resolved them as follows:

1. **Title-menu-to-gameplay witness — absent.** The runner has mailbox semantic output and a typed register-eval channel, but this route has no source-grounded transition signal with a distinguishing control. The result reports `absent`, limits proof to patched-build input-to-video/replay, and leaves original startup timing and audio correctness unestablished. [VERIFIED: runner/run.c:623-697,755-780,1321-1345; runner/result.c:50-60; 31-RKANOID-RESULT.json]
2. **Recurring CI cost and distinct value — retain existing ARM registration.** Admission controls, the bounded route and full local workflow passed. The result names its distinct source-built guest/input/frame/replay failure class and records 114.87 s full workflow wall time. Route/control JUnit times are 18.2752 s and 5.406 s, without treating parallel per-test values as marginal wall time. Hosted time is unmeasured. Do not add another lane. [VERIFIED: 31-RKANOID-RESULT.json]
3. **Header/logo status — bounded.** The artifact is a raw image without a standard cartridge header; generated logo status remains `unverified` because the source/build evidence does not establish it. This does not block a bounded run or raise its claim ceiling. [VERIFIED: tests/fixtures/rkanoid-homebrew-NOTICE.md; 31-RKANOID-RESULT.json]

## Environment Availability

Host availability probes only; no guest route was launched. [VERIFIED: host probes; tests/gates/homebrew_rkanoid.cmake:8-10,44-53]

| Dependency | Available | Version |
|------------|-----------|---------|
| CMake | Yes | 4.4.3 |
| Git | Yes, but not invoked by the final route | 2.41.0 |
| patch | Yes | 2.0-12u11 |
| GNU Make | Yes | 3.81 |
| Python 3 | Yes | 3.15.2 |
| Locked darwin-arm64 compiler and built runner | Yes | xPack 15.2.1-1.1 / current build |

## Validation Architecture

Nyquist validation and security checks are enabled. [VERIFIED: .planning/config.json:21-26,57-70]

| Requirement | Automated evidence | Gap |
|-------------|--------------------|-----|
| FIX-01 | CMake admission control and pinned raw-file source lock with offline refusal controls | Verified in the final route and targeted tests |
| FIX-02 | Three-run headless integration with separate stop/witness/raw-frame/replay observations | Verified at a common frame boundary in the final route |
| HOME-01 | Source-built route in the existing diagnostics ARM workflow | Verified locally; no hosted or broad compatibility claim |

The admission negative control is registered in diagnostics ARM and avoids network/build/guest work. `cmake --workflow --preset diagnostics-arm` passed locally at the final phase HEAD; no hosted timing or qualification was collected.

## Security Domain

Relevant risks are fixture provenance/rights, manifest drift, and untrusted source/build inputs. [VERIFIED: .planning/config.json:57-70; AGENTS.md:33-41,159-166]

| ASVS Category | Applies | Control |
|---------------|---------|---------|
| V2 Authentication | No | No account authentication in route |
| V3 Session Management | No | No frontend session |
| V4 Access Control | Limited | Gate recurring CI use on permitted-use/rights data |
| V5 Input Validation | Yes | Manifest checks, row-to-pin comparisons, bounded inputs |
| V6 Cryptography | Narrowly | Existing SHA-256 and pinned digests; do not infer rights |

## Sources

### Primary

- AGENTS.md and Phase 31 CONTEXT.md: project constraints and binding scope.
- Workstream REQUIREMENTS.md and ROADMAP.md: FIX-01, FIX-02, HOME-01.
- tests/gates/homebrew_rkanoid.cmake, tests/fixtures/manifest.json, cmake/CheckManifest.cmake, runner/main.c, runner/run.c, runner/result.c: route/admission/result code.
- CMakeLists.txt, tests/inventory/diagnostics-arm.txt, CMakePresets.json, .github/workflows/ci.yml: CTest and hosted lane wiring.
- rkanoid notice/patch and toolchain/arm-none-eabi.lock: fixture/build evidence.

### Secondary

- [CMake 3.25 string(JSON) documentation](https://cmake.org/cmake/help/v3.25/command/string.html#json).

## Metadata

- Standard stack: HIGH; read from project build files, lock, and host probes.
- Route wiring: HIGH; verified in-repo registration, workflow, and gate.
- Semantic witness: MEDIUM; absent is expected, candidate observer not run on this route.
- CI cost/disposition: HIGH for local timing and disposition; hosted cost remains unknown.
- Research date: 2026-12-02; valid until 2027-01-01 or until manifest/result-channel/toolchain/CI wiring changes.
