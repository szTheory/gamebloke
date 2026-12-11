# Phase 21: Installed Consumer Proof and LibFuturo Fit - Research

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

<!-- DATA_7a31cf20_START -->
## Phase Boundary

Deliver an independently buildable C consumer that uses only Phase 20's installed public API after both its source and build trees have been relocated. Run it against a newly authored, original BIOS-free diagnostic under the owner's explicit local Phase 21 permission. Record provenance, build recipe, digest, license/notice, BIOS mode, expected results, and permitted use. Assert guest semantics and literal raw video/audio values separately from hashes. Prove documented refusal statuses and unchanged observations/buffers for invalid size, capacity, and budget requests. Use the real API and consumer evidence to assess LibFuturo's fit for input timing, bounded work, output ownership, and evidence semantics. This phase does not authorize public CI use or redistribution of the generated diagnostic, adopt LibFuturo, change its contract, alter Playstead, or claim hardware accuracy or broad compatibility.

### Implementation Decisions

#### Diagnostic rights
- Owner authorized creating and using one original BIOS-free diagnostic for local Phase 21 consumer verification only. Record its source, source revision, build recipe, digest, license/notice, BIOS mode, expected results, and permitted use. Keep generated ROM bytes under an ignored local build directory; do not add this fixture to public CI or redistribute/upload it. — **Reversibility:** one-way — the owner granted a specific fixture-use boundary, and any wider use needs separate authority.

#### Installed consumer
- The example must compile and run against only the relocated GameblokeCoreApi package's public header and library, outside both the repository source and build trees.
- Keep the C consumer runnable by a developer and let a separate local check build/install/relocate it; preserve the existing API v1 contract and canonical machine implementation.

#### Evidence and refusal behavior
- Use fresh machine state, deterministic timestamped input, and a finite guest-cycle bound. Assert the diagnostic's semantic result plus literal raw video and audio values; use hashes only for identity and repeatability.
- Compare public observations and caller buffers before and after invalid size, insufficient-capacity, and exhausted-budget requests, then prove a valid retry where applicable.

#### LibFuturo fit
- Compare the actual Gamebloke API and relocated-consumer observations with LibFuturo's current public contract in the four requirement dimensions. Treat this as a read-only assessment; dependency adoption and contract changes remain separate decisions.

#### Decided autonomously
- [Consumer packaging] Q: Where should the runnable consumer and relocation check live? → Selected: Keep a small developer-facing C consumer separately buildable from the installed package, with its temporary build/install/relocation harness in the local verification path — this file layout can be changed before downstream callers adopt it.
- [LibFuturo assessment] Q: Should this phase link or modify LibFuturo? → Selected: Inspect and compare its existing public API/profile evidence without adding a dependency or editing its repository — the phase only requires a fit report, so a later integration decision remains open.
- [Evidence format] Q: Should output hashes be the expected-value oracle? → Selected: Assert independently derived guest and literal raw A/V expectations, and retain hashes only for identity/repeatability — this is required by EVID-02 and is easy to refine before the consumer is adopted.

### the agent's Discretion
Choose exact source/build directory names, the minimal guest program, literal output values, temporary directory strategy, and report/table layout while preserving the scope, rights limit, and API contract above.

### Deferred Ideas (OUT OF SCOPE)
No new product capabilities were raised. LibFuturo adoption, changes to either API, public CI/redistribution of this diagnostic, Playstead integration, new cartridge devices, hardware qualification, and release remain outside this phase or require separate authority.
<!-- DATA_7a31cf20_END -->

Source: [21-CONTEXT.md](21-CONTEXT.md#L7-L70).
</user_constraints>

## Project Constraints (from AGENTS.md)

- Keep host clocks, filesystem work, physical input discovery/mapping, presentation, persistent writes, and multiplayer outside deterministic machine behavior; keep one canonical machine behind adapters. [VERIFIED: AGENTS.md:25-30]
- Compare LibFuturo with a real Gamebloke core and consumer before any adoption, contract extension, or qualification claim. Add no new runtime dependency for this phase. [VERIFIED: AGENTS.md:28-34; 21-CONTEXT.md:27-33]
- Do not commit or upload ROM/BIOS/save bytes or unlicensed test content. Record fixture provenance, revision, build recipe, digest, license/notice, BIOS requirement, and permitted use; a digest does not grant rights. [VERIFIED: AGENTS.md:35-39, 140-145]
- Treat ROMs and declared extents as untrusted. Validate size and range before allocation or state mutation; document refusal status and state/buffer postconditions. [VERIFIED: AGENTS.md:140-145]
- Use fresh state and timed input; keep guest semantics, elapsed guest time, logical input, raw video, raw audio, and host presentation as separate observations. Hashes establish identity/repeatability only. [VERIFIED: AGENTS.md:107-114]
- If a required host compiler or verification tool is missing, check a pinned Docker lane before installing host dependencies. Keep meaningful negative controls and skipped checks visible; add CI only for a distinct recurring failure class. [VERIFIED: AGENTS.md:87-100, 115-128]
- Do not claim hardware accuracy, broad compatibility, release, or qualification outside the exact machine/profile and evidence actually exercised. [VERIFIED: AGENTS.md:40-43, 134-136]

## Phase Requirements

<!-- DATA_3d8f14c2_START -->
| ID | Description | Research Support |
|----|-------------|------------------|
| CONS-01 | A small C consumer builds and runs against the installed public headers and libraries after relocation outside both the source and build trees, without accessing private machine structures. | Use the installed imported target from a relocated prefix and keep the consumer dependent on the single public header; validate that compiler and linker inputs do not fall back to repository paths. |
| EVID-01 | The consumer runs a rights-reviewed, original BIOS-free diagnostic whose manifest records source, revision, build recipe, digest, license/notices, BIOS mode, expected results, and permitted use; no commercial ROM, BIOS dump, or private save is required. | Use a new source-bound diagnostic and manifest/notice; generate image bytes only in an ignored local build directory and exclude the ROM-backed check from public CI and uploads. |
| EVID-02 | Fresh consumer runs assert guest semantics and literal raw video/audio expectations independently of output hashes, while hashes are used only to establish identity or repeatability. | Record the guest mailbox/result and literal selected BGR555LE pixels and S16LE samples as expectations; compare fresh runs and retain hashes only as identity/replay evidence. |
| INT-01 | A fit report evaluates LibFuturo against the real Gamebloke API and relocated consumer, including input timing, bounded advancement, output ownership, and evidence semantics; adoption and contract changes remain separate decisions. | Compare the four dimensions against actual consumer outputs and the inspected LibFuturo header/docs state; use the pinned revision and dirty-tree record below. |
<!-- DATA_3d8f14c2_END -->

Source: [REQUIREMENTS.md](../../v5.0-REQUIREMENTS.md#L19-L27).

## Summary

Phase 20 already exposes the narrow v1 package this phase needs: an opaque C handle, a separately installed target/header, timestamped logical input, guest-cycle bounds, caller-owned raw output, and documented transactional refusals. [VERIFIED: include/gamebloke/gamebloke_v1.h:13-25, 40-67, 219-234; CMakeLists.txt:175-206; docs/core-api-v1.md:10-18, 98-118, 137-160]

Primary recommendation: deliver a small C17 consumer plus a separate local relocation check. Install only the existing GameblokeCoreApi component, move its prefix and consumer source/build roots under fresh temporary names outside the repository, configure with only that prefix, and run the consumer against the new local-only diagnostic. Do not register the ROM-backed run in public CI. [VERIFIED: 21-CONTEXT.md:16-33; docs/core-api-v1.md:16-38; CMakeLists.txt:192-206; CITED: https://cmake.org/cmake/help/latest/guide/importing-exporting/index.html]

The final fit report should compare observed Gamebloke behavior against LibFuturo in four rows, one each for input timing, bounded work, output ownership, and evidence semantics. Record the actual LibFuturo source revision and working-tree state because the inspected checkout is dirty; do not link it or change its contract during this phase. [VERIFIED: 21-CONTEXT.md:27-33; observed git state at `$LIBFUTURO_CHECKOUT`, HEAD 4177a43e67312e2db88ab21cba13aa7350063105]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Opaque machine lifecycle, guest input/time, and raw media | API / Backend | — | The public library wraps the canonical machine; persistent files and host timing remain out of scope. [VERIFIED: AGENTS.md:25-30; docs/core-api-v1.md:10-14, 40-60] |
| Standalone consumer and installed package discovery | Browser / Client (native consumer) | API / Backend | The consumer calls the installed C API via its exported CMake target, with no private machine header. [VERIFIED: 21-CONTEXT.md:19-21, 43-55; docs/core-api-v1.md:16-38] |
| Original guest diagnostic and its rights/provenance record | API / Backend test fixture | — | The diagnostic is untrusted guest input. Its bytes are local-only; its manifest records the authorization and evidence boundary. [VERIFIED: 21-CONTEXT.md:16-17, 23-25; AGENTS.md:35-43, 140-145] |
| Relocation orchestration and evidence report | API / Backend developer tooling | — | The local script stages package/consumer roots, checks required artifacts, and feeds the fit report without becoming runtime core behavior. [VERIFIED: 21-CONTEXT.md:19-21, 30-33] |

## Standard Stack

### Core

| Library / Tool | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| Gamebloke C Core API | v1 symbols; current profile version 16 | Consumer interface and canonical machine access | Already implemented in Phase 20; Phase 21 must preserve this boundary. [VERIFIED: docs/core-api-v1.md:1-14; profiles/agb.json:2-10] |
| C | C17 | Consumer and original BIOS-free guest generator | The repository builds the core as strict C17. [VERIFIED: CMakeLists.txt:20-22] |
| CMake package exports | minimum 3.25; local 4.4.3 | Install/relocate the API and configure the external consumer | The current component exports the library/header and target; the official guide specifies relocation through installed exports and relative imported-target paths. [VERIFIED: CMakeLists.txt:1, 192-206; command cmake --version; CITED: https://cmake.org/cmake/help/latest/guide/importing-exporting/index.html] |
| CTest | local 4.4.3 | Existing focused API checks and canonical workflow | Phase 20 already registers the API selectors in the existing test system. [VERIFIED: tests/core.cmake:96-106; command ctest --version] |
| Pinned xPack GNU Arm Embedded toolchain | 15.2.1-1.1 | Build the original GBA diagnostic image | Existing toolchain check passes locally for darwin-arm64; reuse the existing pinned toolchain, not a new dependency. [VERIFIED: scripts/fetch-toolchain.sh --check --host darwin-arm64 --root build/toolchains; STATE.md:609] |

### Supporting

| Tool | Version | Purpose | When to Use |
|------|---------|---------|-------------|
| Ninja | 1.13.2 | Local CMake generator | Use where the project's current preset selects Ninja; no extra install is needed on this host. [VERIFIED: command ninja --version] |
| CMake SHA-256 support / existing runner digest code | Existing | Bind the generated image and evidence files to identity | Use a built-in or existing project digest implementation; do not add a hashing package or treat the digest as an expected-value oracle. [VERIFIED: CMakeLists.txt:143-154; AGENTS.md:35-39, 107-111] |

The source values behind the project API/profile/C-language rows are:

<!-- DATA_16ce772b_START -->
~~~json
"profile_version": 16,
"id": "agb",
"boot": "direct-start",
"bios_provider": "none",
"kind": "rom-only"
~~~
~~~cmake
cmake_minimum_required(VERSION 3.25)
set(CMAKE_C_STANDARD 17)
~~~
<!-- DATA_16ce772b_END -->

[VERIFIED: profiles/agb.json:2-10; CMakeLists.txt:1, 20-22]

**No external package installation is proposed.** No Package Legitimacy Audit is required for this phase. [VERIFIED: 21-CONTEXT.md:30-33; .planning/config.json:3]

### Alternatives Considered

No alternative API or integration route is open for this phase: the locked decision is a read-only LibFuturo assessment with no dependency link or contract change. The implementation should use the Phase 20 imported package, not create a second wrapper. [VERIFIED: 21-CONTEXT.md:27-33]

### Installed consumer example

The checked-in API guide gives the package-discovery pattern:

<!-- DATA_28bd64a1_START -->
~~~cmake
find_package(gamebloke CONFIG REQUIRED)
target_link_libraries(my_host PRIVATE gamebloke::api)
~~~
<!-- DATA_28bd64a1_END -->

[VERIFIED: docs/core-api-v1.md:25-28]

The package values are also declared by the install rules:

<!-- DATA_4b3c82f0_START -->
~~~cmake
install(TARGETS gamebloke_core EXPORT GameblokeCoreApiTargets
  ARCHIVE DESTINATION lib COMPONENT GameblokeCoreApi EXCLUDE_FROM_ALL)
install(FILES include/gamebloke/gamebloke_v1.h
  DESTINATION include/gamebloke COMPONENT GameblokeCoreApi
  EXCLUDE_FROM_ALL)
install(EXPORT GameblokeCoreApiTargets FILE gameblokeTargets.cmake
  NAMESPACE gamebloke:: DESTINATION lib/cmake/gamebloke
  COMPONENT GameblokeCoreApi EXCLUDE_FROM_ALL)
~~~
<!-- DATA_4b3c82f0_END -->

[VERIFIED: CMakeLists.txt:192-206]

## Architecture Patterns

### System Architecture Diagram

~~~mermaid
flowchart LR
  source[Original BIOS-free diagnostic source] --> builder[Pinned local guest toolchain]
  builder --> bytes[Ignored local ROM bytes]
  subgraph temp[Fresh temporary roots]
    install[Relocated GameblokeCoreApi prefix]
    csrc[Standalone C consumer source]
    cbld[Standalone consumer build tree]
  end
  csrc --> discover[find_package from relocated prefix]
  install --> discover
  discover --> consumer[Consumer calls opaque v1 API]
  bytes --> consumer
  consumer --> core[Canonical AGB machine]
  core --> observations[Guest mailbox and cycle observations]
  core --> video[Caller-owned raw video]
  core --> audio[Caller-owned raw audio]
  observations --> assertions[Semantic and literal assertions]
  video --> assertions
  audio --> assertions
  assertions --> report[Local evidence record and LibFuturo fit report]
~~~

The diagram separates the installed package, local fixture, and guest observations. Keep the guest machine free of file and host-device work. [VERIFIED: AGENTS.md:25-30; 21-CONTEXT.md:7-10, 19-28]

### Recommended Project Structure

~~~text
examples/installed-consumer/
  CMakeLists.txt        # Finds only gamebloke::api
  consumer.c            # Complete public API journey
scripts/
  check-installed-consumer.sh  # Local install/relocate/build/run harness
build/phase21-local/
  diagnostic.gba        # Generated local-only bytes; ignored
.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/
  fixture-manifest.json # Rights and provenance metadata; no ROM bytes
  LIBFUTURO-FIT.md      # Evidence-based four-dimension comparison
~~~

The layout and exact names are recommendations under the phase's discretion, not existing paths. Keep generated diagnostic bytes under a build directory matched by the existing ignore rule. [ASSUMED: proposed layout; .gitignore:1-10]

The current source says the project fixture manifest schema is gamebloke.manifest/1:

<!-- DATA_6b29e10c_START -->
~~~json
"schema": "gamebloke.manifest/1"
~~~
<!-- DATA_6b29e10c_END -->

[VERIFIED: tests/fixtures/manifest.json:1-3; tests/fixtures/audio-manifest.json:1-3]

The current AGB profile selected by the public API reports these exact selectors and version:

<!-- DATA_42c2f771_START -->
~~~json
"profile_version": 16,
"id": "agb",
"machine": "agb",
"boot": "direct-start",
"bios_provider": "none",
"kind": "rom-only"
~~~
<!-- DATA_42c2f771_END -->

[VERIFIED: profiles/agb.json:2-10]

### Pattern 1: Installed-only consumer

**What:** Build a separate CMake project that includes only the public header and links only the exported target. The existing guide identifies the public header as gamebloke/gamebloke_v1.h and the API package component as GameblokeCoreApi. [VERIFIED: docs/core-api-v1.md:25-38]

**When to use:** For CONS-01, whenever confirming the installed boundary or a downstream consumer journey.

**Example public API surface:**

<!-- DATA_0f7a39de_START -->
~~~c
typedef struct gbl_v1_machine gbl_v1_machine;
gbl_v1_status gbl_v1_create(const gbl_v1_config *config,
                            gbl_v1_machine **out_machine);
gbl_v1_status gbl_v1_load_rom(gbl_v1_machine *machine,
                              const gbl_v1_rom *rom);
gbl_v1_status gbl_v1_set_input(gbl_v1_machine *machine,
                               const gbl_v1_input_timeline *timeline);
gbl_v1_status gbl_v1_advance(gbl_v1_machine *machine,
                             const gbl_v1_advance_options *options,
                             gbl_v1_advance_result *result);
gbl_v1_status gbl_v1_observe(const gbl_v1_machine *machine,
                             gbl_v1_observation *observation);
gbl_v1_status gbl_v1_read_video(const gbl_v1_machine *machine,
                                const gbl_v1_video *video);
~~~
<!-- DATA_0f7a39de_END -->

[VERIFIED: include/gamebloke/gamebloke_v1.h:13, 219-234]

**Relocation checks:** Install the named component to a temporary prefix; move that prefix; copy the consumer sources to a directory outside the repository; configure a new binary directory with the relocated prefix as its only package search root; then build and run. Inspect the exported target and compile/link inputs for repository source/build paths. This directly tests the documented installed target, and CMake warns that build-tree exports are not relocatable. [VERIFIED: CMakeLists.txt:192-206; CITED: https://cmake.org/cmake/help/latest/guide/importing-exporting/index.html]

### Pattern 2: Source-bound local diagnostic

**What:** Generate one original BIOS-free ROM from a small deterministic guest program and bind it to the consumer evidence with a manifest and notice. Reuse the existing manifest shape only; do not reuse any existing fixture or notice. Existing local audio fixture metadata demonstrates the requested source, commit, recipe, toolchain, artifact digest, BIOS mode, expected provenance, and local-only scope. [VERIFIED: tests/fixtures/audio-manifest.json:1-33; tests/fixtures/audio-NOTICE.md:1-14; 21-CONTEXT.md:16-17]

**Rights handling:** Record the owner's explicit local Phase 21 authorization and “no redistribution” limit; do not assign a permissive license or copy the earlier fixture's license declaration. Keep the generated ROM bytes ignored, local, and absent from public-CI inputs and uploads. The state file says the project has no LICENSE and has a separate open license decision, so fixture permission must remain narrower than a general project license. [VERIFIED: .planning/STATE.md:608; AGENTS.md:35-39; 21-CONTEXT.md:16-17; git check-ignore -v build/phase21-local/diagnostic.gba]

The existing ignore patterns include:

<!-- DATA_91cf0a73_START -->
~~~text
/build*/
*.gba
~~~
<!-- DATA_91cf0a73_END -->

[VERIFIED: .gitignore:1-10]

**Expected outputs:** Use a guest mailbox/result for semantic completion, literal selected raw video pixels, and literal raw audio samples. Determine those expected values independently from the hash; use a wrong-input or intentionally wrong expected-value control to show the assertions fail. Keep the diagnostic's source, source revision, toolchain/recipe, image digest, BIOS requirement, notice, expected values, and permitted-use entry in the manifest. [VERIFIED: 21-CONTEXT.md:16-25; docs/core-api-v1.md:122-160; AGENTS.md:107-111]

### Pattern 3: Failure-atomic refusal and retry

**What:** Snapshot public observation fields and fill output spans/result structs with sentinels. Exercise an undersized descriptor, an insufficient output buffer, and a positive budget that ends after staged guest work but before the unit goal. Check the documented status and unchanged observations/result/media, then retry with valid parameters and compare against a fresh equivalent run. The API docs promise rollback for non-OK calls, and the public C enums name the relevant status values. [VERIFIED: docs/core-api-v1.md:62-76, 98-118, 145-160]

The exact status values in the header are:

<!-- DATA_0a73d9c4_START -->
~~~c
GBL_V1_INVALID_ARGUMENT = 1,
GBL_V1_INSUFFICIENT_CAPACITY = 6,
GBL_V1_WORK_EXHAUSTED = 7,
~~~
<!-- DATA_0a73d9c4_END -->

[VERIFIED: include/gamebloke/gamebloke_v1.h:40-51]

Use a positive too-small budget rather than only a zero-budget preflight refusal so the test covers discarded staged progress. Capacity refusal should occur after the requested capture has enough expected output to make the one-byte-short buffer meaningful. [VERIFIED: docs/core-api-v1.md:100-118, 145-160; inference from the documented staged execution]

## LibFuturo Fit Assessment

### Inspected source state

Inspected `$LIBFUTURO_CHECKOUT` read-only at HEAD 4177a43e67312e2db88ab21cba13aa7350063105 on 2026-11-23. Its working tree was dirty: focused status showed modifications to CMakeLists.txt, include/libfuturo/libfuturo.h, docs/muhtari-profile.md, and docs/gabbaboy-profile.md. The current header includes uncommitted Muhtari-only input macros. The following comparison describes the inspected working tree, not solely the commit contents; refresh this state before completing the fit report if those files change. [VERIFIED: git rev-parse HEAD and focused git status/diff in `$LIBFUTURO_CHECKOUT` on 2026-11-23]

The modified header currently contains:

<!-- DATA_c49a70b3_START -->
~~~c
#define LF_MUHTARI_NTSC_V1_INPUT_CONSOLE_RESET UINT32_C(0x00010000)
#define LF_MUHTARI_NTSC_V1_INPUT_CONSOLE_SELECT UINT32_C(0x00020000)
~~~
<!-- DATA_c49a70b3_END -->

[VERIFIED: `$LIBFUTURO_CHECKOUT`/include/libfuturo/libfuturo.h:78-80, inspected working tree at HEAD 4177a43e67312e2db88ab21cba13aa7350063105]

The current LibFuturo README lists synthetic-v1, Nesturbator NES, Muhtari API 7/8 NTSC/PAL, and GabbaBoy DMG profiles; the modified GabbaBoy profile guide also describes a separate CGB profile. The phase context explicitly says the local checkout has no GBA profile, so do not present another console profile as a GBA compatibility route. [VERIFIED: `$LIBFUTURO_CHECKOUT`/README.md:3-11; `$LIBFUTURO_CHECKOUT`/docs/gabbaboy-profile.md:3-14; 21-CONTEXT.md:53-56]

Profile identifiers documented by the inspected checkout include:

<!-- DATA_81d2f603_START -->
~~~text
synthetic-v1
nesturbator-ntsc-v1
muhtari-ntsc-v1
muhtari-ntsc-v2
muhtari-pal-v1
gabbaboy-dmg-v1
gabbaboy-cgb-v1
~~~
<!-- DATA_81d2f603_END -->

[VERIFIED: `$LIBFUTURO_CHECKOUT`/README.md:4-8; `$LIBFUTURO_CHECKOUT`/CMakeLists.txt:81-87; `$LIBFUTURO_CHECKOUT`/docs/gabbaboy-profile.md:3-14]

The Gamebloke profile and public raw-format selectors relevant to the comparison are:

<!-- DATA_12eae749_START -->
~~~json
"profile_version": 16,
"id": "agb",
"machine": "agb",
"boot": "direct-start",
"bios_provider": "none",
"kind": "rom-only"
~~~
~~~c
GBL_V1_VIDEO_BGR555_LE = 1
GBL_V1_AUDIO_S16_LE = 1
~~~
~~~c
LF_INPUT_AT_ADVANCE_START = 1
LF_VIDEO_GRAY8 = 1
LF_VIDEO_RGB24 = 2
LF_VIDEO_INDEX8 = 3
LF_AUDIO_S16_NATIVE = 1
~~~
<!-- DATA_12eae749_END -->

[VERIFIED: profiles/agb.json:2-10; include/gamebloke/gamebloke_v1.h:123-129; `$LIBFUTURO_CHECKOUT`/include/libfuturo/libfuturo.h:44-56]

| Dimension | Gamebloke observation to capture | LibFuturo contract evidence | Fit / gap for this phase |
|-----------|----------------------------------|-----------------------------|--------------------------|
| Input timing | Report the scheduled event timestamps and observed current/applied/pending masks, tied to master cycles. The Gamebloke profile is agb, direct-start, no BIOS provider, ROM-only. | LibFuturo exposes pending logical button state; its shared input sampling enum has only advance-start sampling. Profiles define the input mask and exact point. | Partial fit: logical state is common; cycle-timestamped intra-advance events are more precise than the shared frame/advance-start contract. Do not equate a frame with fixed guest cycles without profile evidence. [VERIFIED: docs/core-api-v1.md:78-96; `$LIBFUTURO_CHECKOUT`/include/libfuturo/libfuturo.h:44-46, 321-322; `$LIBFUTURO_CHECKOUT`/docs/contract.md:79-105] |
| Bounded work | Capture requested cycle budget, start/end guest cycles, elapsed cycles, instruction progress, result outcome, and actual mailbox state. | LibFuturo request uses profile work units; profile metadata provides max/atomic/overshoot fields and result reports actual/overshoot units plus optional source-reported ticks. | Partial fit: both expose profile-bounded guest work and actual progress, but Gamebloke's bound is cycles while LibFuturo's unit and overshoot are profile-defined. A frame limit is not the same measurement as a cycle ceiling. [VERIFIED: docs/core-api-v1.md:98-118; `$LIBFUTURO_CHECKOUT`/include/libfuturo/libfuturo.h:115-155, 169-204; `$LIBFUTURO_CHECKOUT`/docs/contract.md:88-121] |
| Output ownership | Confirm caller-owned buffers, exact format/endian, written extents, and unchanged bytes on every tested refusal. | LibFuturo output request uses caller-provided video/audio spans; shared contract says output pointers are not retained, but spans must be disjoint and valid, with overlap detection not promised. | Ownership aligns; validation strength and formats differ. Gamebloke returns BGR555LE video and S16LE audio. LibFuturo's shared enum lists Gray8/RGB24/Index8 and native-endian S16; any adapter would need explicit conversion and per-profile extent/cadence handling. [VERIFIED: docs/core-api-v1.md:137-160; `$LIBFUTURO_CHECKOUT`/include/libfuturo/libfuturo.h:48-60, 111-125; `$LIBFUTURO_CHECKOUT`/docs/contract.md:38-66] |
| Evidence semantics | Record profile/version, BIOS/cartridge mode, semantic mailbox result/case, progress, model limits, and literal raw A/V expectations. | LibFuturo profile/result structures expose build/core IDs, revisions, work/time, sampled input, output-valid flags, output format/geometry/cadence, and optional ticks; the shared result has no Gamebloke mailbox field. | Partial fit: rich profile/build and raw-output metadata exists, but guest-level pass/fail semantics remain profile/consumer-specific. The fit report must derive meaning from the actual consumer and not use hashes or another emulator as correctness oracle. [VERIFIED: docs/core-api-v1.md:120-135; `$LIBFUTURO_CHECKOUT`/include/libfuturo/libfuturo.h:127-155, 169-204; `$LIBFUTURO_CHECKOUT`/README.md:33-48] |

LibFuturo's own shared contract calls its C API experimental and says it is neither a stable binary ABI nor a security boundary. Keep that limitation distinct from Gamebloke's v1 native ABI statement, and treat dependency adoption as a later decision. [VERIFIED: `$LIBFUTURO_CHECKOUT`/docs/contract.md:1-6; `$LIBFUTURO_CHECKOUT`/README.md:33-38; docs/core-api-v1.md:3-8; 21-CONTEXT.md:27-33]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Installed package discovery | Custom include/library search paths that can silently fall back to the repository | CMake find_package and imported gamebloke::api target | This proves the exported package's usage requirements and relocation boundary. [VERIFIED: docs/core-api-v1.md:16-38; CITED: https://cmake.org/cmake/help/latest/guide/importing-exporting/index.html] |
| Machine implementation | A second emulator/core or a LibFuturo adapter in this phase | Existing canonical machine behind the public v1 API | The phase requires consumer evidence and a read-only fit report. [VERIFIED: AGENTS.md:28-30; 21-CONTEXT.md:19-21, 27-33] |
| Hashing as oracle or custom fixture tracker | A digest-only correctness test or a new hashing dependency | Literal semantic/raw observations plus the existing manifest/digest mechanisms | Hashes bind exact bytes, not rights or correctness. [VERIFIED: AGENTS.md:35-39, 107-111; CMakeLists.txt:143-154; tests/fixtures/manifest.json:1-3] |
| Fixture licensing | Borrow an existing notice or infer rights from a hash | New notice scoped to the owner's local Phase 21 grant | Existing local-use rights are fixture-specific; this phase has a narrower explicit authorization. [VERIFIED: 21-CONTEXT.md:16-17; tests/fixtures/audio-NOTICE.md:9-14] |

**Key insight:** Most phase risk is at boundaries: accidental private-header linkage, a package that resolves through the original source/build tree, a local-only ROM entering CI or an upload, and a digest being mistaken for independent evidence. Make those failures visible in the local harness. [VERIFIED: 21-CONTEXT.md:7-28; AGENTS.md:35-43, 87-114]

## Common Pitfalls

### Pitfall 1: Testing the build tree instead of the installed package

**What goes wrong:** A consumer succeeds because it finds headers or libraries under the original Gamebloke source/build tree.

**Why it happens:** CMake build-tree exports intentionally refer to build-tree artifacts and are not relocatable; a consumer configured from an installed package follows a different path. [CITED: https://cmake.org/cmake/help/latest/guide/importing-exporting/index.html]

**How to avoid:** Install the GameblokeCoreApi component, move the install prefix, configure a fresh external consumer with only the moved prefix, and inspect generated compile/link inputs for repository paths. [VERIFIED: CMakeLists.txt:192-206; docs/core-api-v1.md:16-38]

**Warning signs:** The consumer includes gamebloke.h, sees gbl_machine, has a repository include directory, or succeeds when the installed package is absent. [VERIFIED: 21-CONTEXT.md:43-55; docs/core-api-v1.md:3-8, 30-38]

### Pitfall 2: Rights leakage from local verification

**What goes wrong:** A local-only generated diagnostic appears in source control, default CI fixture inventories, packaged artifacts, or upload steps.

**Why it happens:** Existing project diagnostics may have different rights and CI permissions; those scopes do not transfer to the new fixture. [VERIFIED: 21-CONTEXT.md:16-17, 43-50; AGENTS.md:35-39]

**How to avoid:** Place generated bytes in the ignored build tree, verify the path with git check-ignore, keep its manifest permitted-use field local-only, and do not add the fixture to public CI or artifact collection. Record owner authorization rather than inventing a redistribution license. [VERIFIED: .gitignore:1-10; 21-CONTEXT.md:16-17]

**Warning signs:** A new manifest row says public-ci, the generated .gba is tracked, a public workflow selects the local lane, or an uploaded artifact contains the diagnostic. [VERIFIED: 21-CONTEXT.md:16-17; .gitignore:7-19]

### Pitfall 3: Hash-only evidence

**What goes wrong:** Repeated identical output is presented as proof that the guest behavior or A/V values are correct.

**Why it happens:** A digest establishes identity/repeatability but has no independent expected-value meaning. [VERIFIED: AGENTS.md:35-39, 107-111]

**How to avoid:** Assert the guest's semantic mailbox/result and literal selected raw pixels and audio samples, then use hashes only to identify the fixture and compare replay identity. Add a wrong-input or expected-value negative control. [VERIFIED: 21-CONTEXT.md:23-25; docs/core-api-v1.md:120-160]

**Warning signs:** A test passes solely because two hashes match, without checking semantic progress or literal raw values. [VERIFIED: AGENTS.md:107-111]

### Pitfall 4: Trivial refusal coverage

**What goes wrong:** Only preflight refusals are tested, so no late failure proves speculative state and output are discarded.

**Why it happens:** A zero budget or obviously malformed request can fail before any staged work/output exists.

**How to avoid:** Include a positive but insufficient guest-cycle budget and an audio capacity that is one unit short after expected capture work; snapshot observations and sentinels, then retry and compare to a fresh run. [VERIFIED: docs/core-api-v1.md:98-118, 145-160; 21-CONTEXT.md:23-25]

**Warning signs:** Refusal tests do not compare public observations and output buffers before and after, or do not prove a valid retry. [VERIFIED: 21-CONTEXT.md:23-25]

### Pitfall 5: Treating LibFuturo frame units as guest-cycle bounds

**What goes wrong:** An adapter claims the same time semantics when one interface schedules absolute master-cycle events and the other samples pending input at the beginning of an advance.

**Why it happens:** Both interfaces expose logical input and bounded advancement, but the unit and sampling point are profile-defined and not interchangeable. [VERIFIED: docs/core-api-v1.md:86-110; `$LIBFUTURO_CHECKOUT`/include/libfuturo/libfuturo.h:34-46; `$LIBFUTURO_CHECKOUT`/docs/contract.md:79-105]

**How to avoid:** Write the observed event cycle, work unit, input sampling point, and reported elapsed clock into separate fields in the fit report. [VERIFIED: 21-CONTEXT.md:23-28]

**Warning signs:** A frame count is converted to cycles without a profile rule, or a host-time measurement is substituted for guest progress. [VERIFIED: AGENTS.md:107-111; `$LIBFUTURO_CHECKOUT`/docs/contract.md:88-105]

## Code Examples

### Consumer package discovery

Use the existing package pattern shown above: find_package(gamebloke CONFIG REQUIRED) and link gamebloke::api. Do not add a source-tree include directory or private header to the consumer target. [VERIFIED: docs/core-api-v1.md:25-38]

### C API call sequence

The complete small consumer should make this path understandable in one source file: create opaque instance with allocator callbacks; load copied ROM; queue timestamped input; advance within a positive cycle budget; observe mailbox and progress; read raw video/audio; exercise refusal postconditions; retry; destroy. The public functions are declared in the earlier quoted header excerpt. [VERIFIED: 21-CONTEXT.md:60-63; docs/core-api-v1.md:40-60, 78-118, 137-160]

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Consume an in-tree target or build-tree export | Consume the installed target from a relocated prefix | Phase 20 established GameblokeCoreApi; the phase context sets the consumer proof for Phase 21 | CMake installed exports are relocatable when relative install paths are used; build-tree exports are not the relocation proof. [VERIFIED: CMakeLists.txt:192-206; CITED: https://cmake.org/cmake/help/latest/guide/importing-exporting/index.html] |
| Compare runs only by output hash | Assert semantic guest result and literal raw output, with hashes for identity/replay | Locked for Phase 21 | The test establishes expected behavior independently of byte identity. [VERIFIED: 21-CONTEXT.md:23-25; AGENTS.md:107-111] |
| Assume LibFuturo shares Gamebloke time/input semantics | Compare observed contracts per profile and record the gaps | Current LibFuturo docs and Phase 21 fit requirement | Prevents a frame/sample-point abstraction from being described as a master-cycle equivalence. [VERIFIED: `$LIBFUTURO_CHECKOUT`/docs/contract.md:79-105; 21-CONTEXT.md:27-28] |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | A small local-only helper should generate the diagnostic under an ignored build directory; the exact path and whether the source generator is tracked remain planner choices. | Architecture / Pattern 2 | Rights boundary could widen if source or bytes are accidentally committed or uploaded. |
| A2 | A local script named scripts/check-installed-consumer.sh is a useful default name for the relocation harness. | Validation Architecture | Only naming churn if a different existing script convention is selected. |

These are recommendations in the context's discretion area, not owner decisions. No new rights, CI, dependency, API, or compatibility authority is inferred. [VERIFIED: 21-CONTEXT.md:30-36, 67-70]

## Open Questions (RESOLVED)

1. **[RESOLVED] No owner questions remain.** The context assigns exact guest code, expected literal values, temporary paths, and report layout to implementation discretion. Derive the constants from the guest program and record them in the manifest and checks. [VERIFIED: 21-CONTEXT.md:35-36]
2. **[RESOLVED] Refresh the inspected LibFuturo file state before the final fit report.** Plan 21-02 records the actual source revision, working-tree status and relevant file identities through read-only inspection. The observed checkout was dirty, so preserve its edits and identify findings that depend on them. [VERIFIED: git status/diff for `$LIBFUTURO_CHECKOUT` on 2026-11-23]

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| CMake | Consumer configure/install | Yes | 4.4.3; project minimum 3.25 | None needed. [VERIFIED: command cmake --version; CMakeLists.txt:1] |
| C compiler | C17 consumer and host generator | Yes | AppleClang 21.0.0, arm64 | None needed. [VERIFIED: command clang --version; CMakeLists.txt:20-22] |
| CTest | Existing API and local integration selectors | Yes | 4.4.3 | None needed. [VERIFIED: command ctest --version] |
| Ninja | CMake generator | Yes | 1.13.2 | CMake's host generator fallback is available if a preset does not require Ninja. [VERIFIED: command ninja --version] |
| Pinned ARM guest toolchain | Original GBA diagnostic build | Yes | xPack GNU Arm Embedded GCC 15.2.1; toolchain release 15.2.1-1.1 | Pinned checker reports valid local darwin-arm64 installation; no download/install is needed. [VERIFIED: scripts/fetch-toolchain.sh --check --host darwin-arm64 --root build/toolchains] |
| Docker | Required-tool fallback only | Yes | 29.5.2 | Not needed because the required host compiler and pinned guest toolchain are available. [VERIFIED: command docker --version; toolchain check above] |

**Missing dependencies with no fallback:** None observed.

**Missing dependencies with fallback:** None observed.

## Validation Architecture

Nyquist validation is enabled and security enforcement is enabled at ASVS level 1 in the active config:

<!-- DATA_42b5cd70_START -->
~~~json
"nyquist_validation": true,
"security_enforcement": true,
"security_asvs_level": 1
~~~
<!-- DATA_42b5cd70_END -->

[VERIFIED: .planning/config.json:21-26, 49-51]

### Test Framework

| Property | Value |
|----------|-------|
| Framework | CMake + CTest; C17 test and consumer targets |
| Config file | CMakeLists.txt and tests/core.cmake |
| Quick run command | Proposed local-only check: sh scripts/check-installed-consumer.sh |
| Full suite command | cmake --workflow --preset ci |

The canonical local workflow is explicitly documented in the root build file; a standalone ctest invocation is not the full verify command. The local-only consumer/ROM check must remain separate from public CI. [VERIFIED: CMakeLists.txt:120-127; 21-CONTEXT.md:16-21]

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| CONS-01 | C consumer compiles/runs only from the relocated installed package | Integration | sh scripts/check-installed-consumer.sh | No — planned |
| EVID-01 | Original BIOS-free diagnostic provenance/rights manifest matches the local generated image | Manifest + local guest | sh scripts/check-installed-consumer.sh | No — planned |
| EVID-02 | Fresh runs assert mailbox semantics and literal video/audio values; digests identify bytes only | Local guest integration | sh scripts/check-installed-consumer.sh | No — planned |
| INT-01 | Four-dimension fit report cites actual consumer observations and inspected LibFuturo state | Evidence review; manual judgment for fit | Manual report review; no behavior test can establish the judgment | No — planned |

Existing Phase 20 focused CTest selectors are api-v1-smoke, api-v1-lifecycle, api-v1-media, and api-v1-refusal; preserve them and add no requirement to reuse the local-only ROM in those CI inventories. [VERIFIED: tests/core.cmake:96-106; 21-CONTEXT.md:16-21]

The existing selector set is constructed from:

<!-- DATA_62e1b8f4_START -->
~~~cmake
foreach(selector IN ITEMS smoke lifecycle media refusal)
  if(selector STREQUAL "refusal")
    set(api_v1_labels api control core)
  else()
    set(api_v1_labels api core integration)
  endif()
  gbl_add_test(
    NAME api-v1-${selector}
    LABELS ${api_v1_labels}
    COMMAND $<TARGET_FILE:api_v1_test> ${selector})
endforeach()
~~~
<!-- DATA_62e1b8f4_END -->

[VERIFIED: tests/core.cmake:96-106]

### Sampling Rate

- **Per consumer change:** Run the focused local installed-consumer check after the consumer or relocation harness changes.
- **Per integrated phase:** Run the local ROM-backed consumer proof once and the canonical local CI workflow after focused checks; capture actual setup/configure/build/test/post timings.
- **Phase gate:** Both local proof and canonical local workflow must be green before verification; do not schedule hosted CI for the local-only fixture.

These are planning recommendations aligned with the local fixture scope and project verification rules. [VERIFIED: 21-CONTEXT.md:16-21; AGENTS.md:91-100, 115-120]

### Wave 0 Gaps

- [ ] Standalone C consumer source and its own CMakeLists.txt.
- [ ] Local install/relocation/build/run harness with a clean-prefix-only package lookup.
- [ ] New diagnostic source/build recipe and fixture manifest/notice scoped to local Phase 21 use.
- [ ] Literal semantic, pixel, and sample expectations plus at least one negative control.
- [ ] Four-row LibFuturo fit report populated with actual consumer observations and the inspected repository revision/status.

Do not add a public-CI fixture registration for this ROM. The existing public API CTest coverage remains separate. [VERIFIED: 21-CONTEXT.md:16-21; tests/core.cmake:96-106]

## Security Domain

The phase consumes a caller-built C package and untrusted ROM bytes. The active project policy sets security enforcement on and the configured ASVS level to 1. OWASP currently lists stable ASVS 5.0.0; the familiar V2 Authentication/V3 Session/V4 Access/V5 Input Validation/V6 Cryptography labels belong to an older ASVS structure, so use the current versioned categories below. [VERIFIED: .planning/config.json:49-51; CITED: https://owasp.org/projects/asvs?tab=main; https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv]

### Applicable ASVS Categories

| ASVS 5.0.0 Category | Applies | Standard Control |
|---------------------|---------|-----------------|
| V1 Encoding and Sanitization | Yes | Treat the C ABI as unmanaged memory: validate sized descriptors, extents, integer arithmetic, pointer relationships, and buffer ownership; test refusal postconditions. [VERIFIED: include/gamebloke/gamebloke_v1.h:68-95, 185-217; docs/core-api-v1.md:62-76; CITED: https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv] |
| V2 Validation and Business Logic | Yes | Validate profile selectors, ROM length, input ordering, cycle budget, and output capacity at the trusted API boundary. [VERIFIED: docs/core-api-v1.md:62-118; CITED: https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv] |
| V5 File Handling | Conditional | Applies if the consumer opens a local ROM path; use a fixed local fixture path from the harness and validate byte length before passing content to the API. [VERIFIED: docs/core-api-v1.md:78-84; CITED: https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv] |
| V6 Authentication | No | No user authentication feature is in this phase. [VERIFIED: 21-CONTEXT.md:7-10] |
| V7 Session Management | No | No web/user session is in this phase. [VERIFIED: 21-CONTEXT.md:7-10] |
| V8 Authorization | No | No multi-user access-control surface is in this phase. [VERIFIED: 21-CONTEXT.md:7-10] |
| V11 Cryptography | No new cryptography | A digest is used for content identity/repeatability, not authentication, authorization, or rights. [VERIFIED: AGENTS.md:35-39, 107-111; 21-CONTEXT.md:23-25; CITED: https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv] |

### Known Threat Patterns for Native C Consumer

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Short/oversized descriptors, arithmetic wrap, aliased buffers | Tampering / denial of service | Check structure prefixes and checked extents before writes; preserve observations and sentinels on refusal. [VERIFIED: docs/core-api-v1.md:62-76; CMakeLists.txt:167-173] |
| Malformed or excessive ROM extent | Tampering / denial of service | Bound the byte span before allocation, load by copy, and prove the prior machine remains usable after refusal. [VERIFIED: docs/core-api-v1.md:78-84; AGENTS.md:140-145] |
| Local-only fixture leakage | Information disclosure / rights violation | Keep the fixture outside tracked artifacts and all public CI selectors; record its exact permitted use in a notice and manifest. [VERIFIED: 21-CONTEXT.md:16-17; AGENTS.md:35-39] |
| Package resolution through the wrong prefix | Tampering / supply-chain confusion | Use only the moved prefix and verify generated target paths contain no source/build fallback. [VERIFIED: CMakeLists.txt:192-206; CITED: https://cmake.org/cmake/help/latest/guide/importing-exporting/index.html] |

## Sources

### Primary (HIGH confidence)

- Gamebloke Phase 21 context, requirements, Phase 20 public header/API guide/install rules, and profile data — locked scope and source-of-truth contract values.
- LibFuturo public header, README, shared contract, CMake profile selection, and profile documents in `$LIBFUTURO_CHECKOUT`; inspected as a dirty working tree at HEAD 4177a43e67312e2db88ab21cba13aa7350063105 on 2026-11-23.
- Local commands for CMake, C/ARM compilers, Ninja, CTest, Docker, the pinned xPack toolchain check, git status, and ignore evaluation.

### Secondary (MEDIUM confidence)

- [CMake Importing and Exporting Guide](https://cmake.org/cmake/help/latest/guide/importing-exporting/index.html) — installed exports, imported targets, and relocation constraints.
- [OWASP ASVS project](https://owasp.org/projects/asvs?tab=main) and [versioned ASVS 5.0.0 requirements CSV](https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv) — current category names and applicable input/memory/file controls.

### Tertiary (LOW confidence)

- None used.

## Metadata

**Confidence:** MEDIUM

**Confidence breakdown:**
- Standard stack: HIGH — current project files and local tool versions were directly inspected.
- Architecture: HIGH — the installed API and relocation boundary are explicit in Phase 20 files and Phase 21 decisions.
- LibFuturo fit: MEDIUM — public contract/profile files were inspected, but the checkout was dirty and must be refreshed if it changes.
- Security categories: MEDIUM — checked against the current official OWASP ASVS v5.0.0 source and mapped to this native C consumer.

**Research date:** 2026-11-23
**Valid until:** 2026-11-30 for the LibFuturo comparison, or sooner if its inspected public header/docs change.
**Execution scope:** Read-only code/docs inspection and local tool-availability probes only. No source files were modified, no packages installed, and no tests or builds were run.
