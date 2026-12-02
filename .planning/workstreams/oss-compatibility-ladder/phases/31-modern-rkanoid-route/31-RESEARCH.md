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

The existing gate sparse-checks out the pinned modern source subdirectory, applies the exact patch, runs upstream checks/build with the locked xPack compiler, hashes the generated image, then runs identical input twice and a no-Right control once. It checks profile/input/status fields, valid non-black raw frames, image/frame digests, replay equality, and changed-input inequality. [VERIFIED: tests/gates/homebrew_rkanoid.cmake:8-20,55-180,185-287; tests/fixtures/rkanoid-homebrew-NOTICE.md:33-52]

The admission gap is route-specific equality and completeness. Diagnostics build validates the general manifest and generates a fixture index before CTest; the runner checks the built image digest. Neither binds all row facts to the route's separate source/patch/build constants. The manifest schema has no typed source-scope or save/peripheral fields; the route script begins source operations after local runner/toolchain/patch checks. Put a fail-closed row-to-pin check before git init/fetch, patch, make, and guest runs; a changed/missing-row negative control must prove refusal before those operations. [VERIFIED: CMakeLists.txt:332-347,606-620,710-719; cmake/CheckManifest.cmake:19-42,215-255,309-435,576-680; tests/gates/homebrew_rkanoid.cmake:24-116]

The route expects semantic state absent. Valid frames and the Right-input hash difference establish input-to-video behavior and replay repeatability for the patched image, not title-menu-to-gameplay progress, original startup timing, audio correctness, or broad compatibility. Actual recurring cost is unmeasured; capture it in the existing ARM lane before deciding disposition. [VERIFIED: tests/gates/homebrew_rkanoid.cmake:202-258,274-292; .planning/workstreams/oss-compatibility-ladder/STATE.md:38-58]

**Primary recommendation:** Keep the existing ARM diagnostics placement for evaluation, add the route-specific preflight and no-fetch negative control, retain the absent-witness ceiling unless a non-invasive source-grounded observer and control qualify, and do not add CI lanes. [CITED: .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-CONTEXT.md:16-28]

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
| Git, make, patch, Python 3 | Host tools | Pinned checkout and upstream build |

The manifest row literally has `"identity":"xPack GNU Arm Embedded GCC 15.2.1-1.1; host-specific archive SHA-256 pins in toolchain/arm-none-eabi.lock"` and `"sha256":null`; the lock has separate darwin-arm64 and linux-x64 archive digests. Use that existing host-specific lock as toolchain authority. [VERIFIED: CMakeLists.txt:1; tests/fixtures/manifest.json:726; toolchain/arm-none-eabi.lock:1-4]

No npm, PyPI, or crates package is introduced. [VERIFIED: tests/gates/homebrew_rkanoid.cmake:44-53; toolchain/arm-none-eabi.lock:1-4]

## Architecture Patterns

### System Architecture Diagram

~~~mermaid
flowchart LR
  CI[Existing ARM diagnostics job] --> BUILD[CMake manifest index]
  BUILD --> ADMIT[Route-specific row-to-pin check]
  ADMIT -->|valid| FETCH[Fetch pinned source]
  ADMIT -->|invalid| REFUSE[Named refusal; no source/build/run; zero passes]
  FETCH --> PATCH[Verify/apply patch]
  PATCH --> MAKE[Checks/build with locked toolchain]
  MAKE --> HASH[Verify generated image]
  HASH --> RUN[Three fresh bounded invocations]
  RUN --> REPORT[Input, stop/witness, frame and replay evidence]
  REPORT --> COST[Measure ARM lane and decide disposition]
~~~

The route-specific admission node is missing; general fixture-index generation does not bind all route facts to the script's active values. [VERIFIED: CMakeLists.txt:606-620; tests/gates/homebrew_rkanoid.cmake:12-18,59-176]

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

These were research uncertainties, not reasons to invent evidence or block a bounded plan. The plan carries each into an explicit execution condition:

1. **Title-menu-to-gameplay witness — conditionally absent.** The runner has mailbox semantic output and a typed register-eval channel bound to a source/address/register; trace capture exists, but no source-grounded rkanoid transition signal and distinguishing control are established. The guest was not run during research. Execution may report a witness only if a source-grounded signal and control can observe the existing route without changing guest code or substantive input. Otherwise report `absent`, limit proof to patched-build input-to-video/replay, and retain original startup timing/audio correctness as unestablished. [VERIFIED: runner/run.c:623-697,755-780,1321-1345; runner/result.c:50-60; CITED: 31-CONTEXT.md:21-24]
2. **Recurring CI cost and distinct value — defer disposition until measured.** Record direct route timing from the ARM diagnostics JUnit and full ARM workflow wall time; if measurements or a distinct source-built guest failure class are unavailable, do not claim retention is justified. Use `retain` only with completed admission/route evidence, a named distinct signal, and observed cost. Do not add another lane. [VERIFIED: CMakePresets.json:172-188; .github/workflows/ci.yml:153-199; .planning/workstreams/oss-compatibility-ladder/STATE.md:38-42]
3. **Header/logo status — report only inspected facts.** The artifact is a raw image without a standard cartridge header. The generated logo status has not been established; inspect the source/build evidence and report it as `unverified` unless that evidence resolves it. This unknown does not block the route from being bounded or the report from stating its ceiling. [CITED: tests/fixtures/rkanoid-homebrew-NOTICE.md:48-52; VERIFIED: tests/gates/homebrew_rkanoid.cmake:169-183]

## Environment Availability

Host availability probes only; no guest route was launched. [VERIFIED: host probes; tests/gates/homebrew_rkanoid.cmake:8-10,44-53]

| Dependency | Available | Version |
|------------|-----------|---------|
| CMake | Yes | 4.4.3 |
| Git | Yes | 2.41.0 |
| patch | Yes | 2.0-12u11 |
| GNU Make | Yes | 3.81 |
| Python 3 | Yes | 3.15.2 |
| Locked darwin-arm64 compiler and built runner | Yes | xPack 15.2.1-1.1 / current build |

## Validation Architecture

Nyquist validation and security checks are enabled. [VERIFIED: .planning/config.json:21-26,57-70]

| Requirement | Automated evidence | Gap |
|-------------|--------------------|-----|
| FIX-01 | CMake admission control with positive row and changed/missing-field refusal control before fixture use | No route-specific admission control yet; generic manifest controls exist |
| FIX-02 | Existing three-run headless integration in diagnostics ARM | Report must separate stop/witness/raw frame/replay |
| HOME-01 | Existing source-build integration in diagnostics ARM | Report must state exact build identity and evidence ceiling |

Quick check: admission negative control in diagnostics ARM, with no source/build/guest work. Full existing hosted command: cmake --workflow --preset diagnostics-arm. It was not run during research.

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
- Route wiring: HIGH; inspected in-repo registration, workflow, and gate.
- Semantic witness: MEDIUM; absent is expected, candidate observer not run on this route.
- CI cost/disposition: LOW; actual cost is unmeasured.
- Research date: 2026-12-02; valid until 2027-01-01 or until manifest/result-channel/toolchain/CI wiring changes.
