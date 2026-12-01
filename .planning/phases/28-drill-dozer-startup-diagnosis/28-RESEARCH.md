# Phase 28: Drill Dozer Startup Diagnosis - Research

**Researched:** 2026-12-01  
**Domain:** Private, bounded commercial-content route diagnosis through Gamebloke runner, Libretro, and RetroArch  
**Confidence:** MEDIUM

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

### Route authority and scope
- Verify the exact local content permission and documented rights basis before any commercial input is read for a route attempt; a digest establishes identity only.
- Verify that the selected RetroArch host is authorized for this exact commercial attempt. Phase 27's host authorization covered its generated diagnostic only.
- Keep game bytes, exact private content identity, traces, and route receipts in ignored local storage; never commit, upload, or use them in public CI.
- Enforce zero save-file reads and writes. If persistent backup data is needed before the target, stop before access and record a `blocking-human` gate.

### Baseline route
- Begin with the current `agb` v16 direct-start, BIOS-none, ROM-only profile; any BIOS-dependent stop must come from Drill Dozer's own trace.
- Reuse the deterministic runner, canonical core, installed Libretro core, and RetroArch setup already in the project; add no dependency without route evidence.
- Treat the deterministic runner and RetroArch as separate executions bound to the same route tuple; neither execution stands in for the other's observations.
- Start every bounded attempt from fresh machine state with a fixed logical input schedule and explicit execution bounds.

### Evidence and refusal behavior
- Use a private, machine-readable route receipt to bind content identity, state freshness, core build, profile/version, BIOS mode, input schedule, bounds, and effective RetroArch core/configuration.
- Report loader admission, guest progress/stop, valid complete frame, Libretro callback, and visible RetroArch presentation/input response independently.
- Mark every unobserved layer as missing or skipped with a reason; refuse launch when required route identity or authority evidence is missing or mismatched.
- Add synthetic checks for the authorization and save-access refusals; they must not open the commercial content or any save file.

### Decided autonomously
- [Baseline route] Q: "Which execution path should establish guest behavior?" → Selected: "Reuse the existing deterministic runner and canonical core." — No dependency or public interface is added, so the choice is local to this phase.
- [Baseline route] Q: "How should the runner and RetroArch results relate?" → Selected: "Keep them as separate executions and bind both to the same route tuple." — Receipt fields can be revised locally without changing machine behavior.
- [Evidence and refusal behavior] Q: "What form should join the attempt identity and layer results?" → Selected: "Use a private machine-readable route receipt." — It has no public consumer and remains local to the diagnostic workflow.
- [Evidence and refusal behavior] Q: "How should unavailable observations appear?" → Selected: "Record each as missing or skipped with a reason." — This is additive reporting detail and does not change the core contract.
- [Evidence and refusal behavior] Q: "How should missing or mismatched route identity behave?" → Selected: "Refuse before launch and cover the refusal with synthetic inputs." — The guard can be adjusted locally before any commercial attempt.

### the agent's Discretion
- Choose receipt field names and storage layout that match existing project conventions while keeping all commercial identities and evidence ignored.
- Reuse existing test targets and helpers where they prove a distinct boundary; do not add recurring CI work without a distinct failure class.

### Deferred Ideas (OUT OF SCOPE)
BIOS provider/profile work, authored BIOS stubs, save-device support, rumble, broad timing/video/audio expansion, and additional commercial titles remain deferred until this route establishes a need and the relevant authority gates are resolved.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DRILL-01 | Each Drill Dozer attempt is bound to fresh machine state, exact local content identity in private evidence, core build, profile/version, BIOS mode, timed logical input, execution bounds, and the effective RetroArch core/configuration. | Existing runner result and Phase 24 private receipt fields cover much of the runner-side tuple; add host authorization, installed core/config identity, freshness, and separate frontend outcome binding. |
| DRILL-02 | A route result distinguishes loader admission or refusal from guest progress, machine bounds, and the guest stop reason. | Preserve the native runner's refusal/status/reason and measured cycle/instruction/budget fields as a distinct nested result. |
| DRILL-03 | A route result reports complete-frame validity, Libretro callback delivery, and visible RetroArch presentation/input response as separate outcomes, with missing or skipped evidence explicit. | Runner `phase10.frame`, adapter callback site, synthetic frontend callback counters, and actual app observation are distinct evidence sources. |
| DRILL-04 | The Drill Dozer route begins under the existing BIOS-free profile; if its trace records a BIOS-dependent stop, the result names the route-specific evidence and the source, profile, and authority decisions required before any BIOS implementation. | Bind current profile bytes and quote the exact profile values; do not transfer Phase 24's Mario Kart trace. |
| DRILL-05 | No existing or new save file is read or written; if crossing a save boundary is required to reach the selected checkpoint, the route stops before file access and records a `blocking-human` gate for owner authorization. | Add a preflight refusal for any save input/access request and synthetic no-read/no-spawn controls. The existing adapter exposes no save-memory buffer, but that alone does not evidence route-level file activity. |
</phase_requirements>

## Project Constraints (from AGENTS.md)

- Keep one canonical machine implementation and keep host clocks, files, controller discovery/mapping, presentation, persistent writes, and transport outside deterministic machine behavior. Prefer the existing shallow stack; add no dependency without route evidence. [PROJECT CONSTRAINT: `AGENTS.md`]
- Do not put commercial ROM/BIOS bytes, private saves, credentials, unlicensed fixtures, private identities, traces, or captures in source control, uploads, or public CI. A digest establishes identity, not permission. Record fixture provenance/licensing for any new redistributable regression. [PROJECT CONSTRAINT: `AGENTS.md`]
- The currently authorized gameplay file scope is regular `.gba` files directly inside `private/owner-roms/gameplay-test/`; do not inspect nested paths or other extensions. Phase 24 remains limited to its three approved roles. The exact ignored `gba_bios.bin` runtime authorization does not authorize BIOS/profile implementation or this task's prohibited BIOS read. [PROJECT CONSTRAINT: `AGENTS.md`]
- State compatibility only for the exact machine/profile/BIOS/cartridge/input route and evidence. A boot, title, hash, or agreement with another emulator does not establish broad compatibility or hardware accuracy. [PROJECT CONSTRAINT: `AGENTS.md`]
- Automate objective behavior at distinct component, guest, installed-consumer, and host boundaries; retain human gates only for authority or judgment the agent cannot establish. Keep refusals and save boundaries explicit, and keep all local outputs in task-owned temporary/ignored storage with cleanup. [PROJECT CONSTRAINT: `AGENTS.md`]
- For this assigned research, do not launch content or start tests. The validation direction below is prospective only. [TASK CONSTRAINT]

## Summary

Reuse the C17 canonical core, deterministic `gamebloke-run`, the existing Libretro adapter, and the isolated RetroArch setup. The useful planning work is a Drill Dozer-specific private preflight/receipt layer that binds both executions to the same content/profile/build tuple while keeping their results separate. Reuse the Phase 24 helper's strict path handling, private receipt validation, and pre-spawn refusal test pattern; do not extend its fixed three-title allowlist or interpret its Mario Kart findings as Drill Dozer evidence. [PROJECT DECISION: `.planning/research/v9.0-drill-dozer/SUMMARY.md:16-26`; VERIFIED: `scripts/verify-retail-triage-local.py:37-45,1350-1423`]

Before reading a game file or launching RetroArch, require both exact-content authority evidence and an authorization for this specific commercial attempt on the selected host. Phase 27 documents the owner-designated macOS arm64 host and RetroArch 1.22.2 for a generated diagnostic; its context explicitly limits the launch to that diagnostic. It does not qualify the host for Drill Dozer. The current `agb` profile remains version 16, direct-start, BIOS provider `none`, and ROM-only. [PROJECT OBSERVATION: `.planning/milestones/v8.0-phases/27-permitted-host-retroarch-first-launch/27-CONTEXT.md:14-24`; VERIFIED: `profiles/agb.json:1-10`]

The source values are verbatim: the Phase 27 receipt says `**Host evidence:** macOS 26.6.2, build 25G83, arm64` and `**Application:** RetroArch 1.22.2, bundle version 1`; the profile file contains `"profile_version": 16`, `"id": "agb"`, `"boot": "direct-start"`, `"bios_provider": "none"`, and `"cart": { "kind": "rom-only" }`. These values identify prior diagnostic evidence and the current profile; they do not grant Phase 28 host or content authority. [VERIFIED: `.planning/milestones/v8.0-phases/27-permitted-host-retroarch-first-launch/27-LAUNCH-RECEIPT.md:4-6`; `profiles/agb.json:1-10`]

**Primary recommendation:** implement the smallest local-only route helper and receipt extension needed to gate authority before content reads, reject save access before file access or process spawn, and record runner, callback, and RetroArch observations independently. Keep any missing authority as a refusal or `blocking-human` gate. The Drill Dozer first blocker, host authorization, and whether the route encounters a save boundary remain unknown. [OWNER DECISION: `28-CONTEXT.md`; PROJECT OBSERVATION: `.planning/research/v9.0-drill-dozer/SUMMARY.md:138-145`]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|--------------|----------------|-----------|
| Content and host authority preflight | Local host/runner orchestration | Private evidence storage | The wrapper can refuse before reading content or launching a process; rights and host authority are outside the emulator core. [INFERENCE: `28-CONTEXT.md`] |
| Guest progress, stop, cycle bound, logical input, and raw frame | Canonical core through deterministic runner | Private receipt writer | The runner owns bounded machine execution and its machine-level result fields. [VERIFIED: `runner/run.h:36-60,194-239`] |
| Libretro callback delivery | Libretro adapter | Synthetic Libretro consumer | The adapter invokes the registered callback; the test consumer can count calls but cannot establish RetroArch presentation. [VERIFIED: `adapters/libretro/gamebloke_libretro.c:403-539`; `tests/libretro_frontend_test.c:324-356`] |
| Visible RetroArch frame and host input response | RetroArch host route | Human/host observation | A runner frame or callback invocation does not establish that the application displayed the frame or accepted host input. [INFERENCE: distinct runner, adapter, and app boundaries in `28-CONTEXT.md`] |
| Route receipt and private artifacts | Local route helper | Ignored task-local storage | Bind identities and evidence locally without adding content bytes or private identifiers to tracked files. [OWNER DECISION: `28-CONTEXT.md`] |

## Standard Stack

| Existing component | Use in this phase | Evidence / limits |
|--------------------|------------------|------------------|
| C17 canonical Gamebloke core | Keep the machine implementation canonical; make no speculative machine/profile change before a Drill Dozer trace identifies a blocker. | The source says `set(CMAKE_C_STANDARD 17)`; the phase context says to reuse the current core. [VERIFIED: `CMakeLists.txt:20`; OWNER DECISION: `28-CONTEXT.md`] |
| `gamebloke-run` and `runner/run.c` | Fresh, bounded guest run with cycle-based input, trace and optional frame capture. | Options include `rom_path`, `cycle_budget`, `input_timeline_present`, `input_events`, `video_output_path`; see exact declaration below. [VERIFIED: `runner/run.h:36-60`] |
| `scripts/verify-retail-triage-local.py` patterns | Reuse receipt validation, ignored private output, path containment, and synthetic pre-spawn refusal patterns only. | Its hard-coded candidate roles are Phase 24-specific. Do not add Drill Dozer to that old authorization scope. [VERIFIED: `scripts/verify-retail-triage-local.py:34-45,523-551,1350-1423`] |
| Existing Gamebloke Libretro core | Exercise the installed in-memory content path and actual `retro_run` callback path. | `retro_load_game` resets and loads the in-memory buffer; the adapter's memory-data/size functions return no buffer. [VERIFIED: `adapters/libretro/gamebloke_libretro.c:571-603,625-635`] |
| Existing isolated RetroArch setup | Prepare a task-local config and explicitly select the installed module. Record the effective config and app/core identities for the commercial attempt. | Current helper is hard-coded to the generated diagnostic and prints a prepared command without running RetroArch. Adapt its isolation pattern, not its fixture authority. [VERIFIED: `scripts/prepare-retroarch.py:18-45,290-352,355-370`] |

No external package or framework is indicated. The phase context explicitly says not to add a dependency without route evidence. Package-legitimacy audit is not applicable unless planning introduces a package despite that constraint. [OWNER DECISION: `28-CONTEXT.md`]

## Codebase Findings and Integration Points

### Existing runner result contract

The runner options already accept a ROM path, bounded cycles, a copied logical input timeline, and optional raw-frame output. The input events are copied before ROM I/O, which gives the wrapper a place to validate and hash the schedule before execution. [VERIFIED: `runner/run.h:36-60`; `runner/run.c:1129-1200`]

```c
typedef struct gbl_runner_options {
    const char *rom_path;
    const char *fixture_id;
    uint64_t cycle_budget;
    /* Logical keypad records are copied before any ROM I/O. When absent, the
     * pointer and count must both be empty; a present empty script is valid. */
    bool input_timeline_present;
    const gbl_input_event *input_events;
    size_t input_event_count;
    /* A non-NULL path requests one valid raw mode-3 frame. */
    const char *video_output_path;
} gbl_runner_options;
```

The exact status values are:

```c
GBL_RUNNER_PASS = 0,
GBL_RUNNER_GUEST_FAIL,
GBL_RUNNER_GUEST_STOP,
GBL_RUNNER_HARNESS_FAIL,
GBL_RUNNER_TIMEOUT,
GBL_RUNNER_CANCELLED,
GBL_RUNNER_MISSING,
GBL_RUNNER_SKIPPED,
GBL_RUNNER_REFUSED
```

The result struct fields include `status`, `reason`, `has_refusal`, `refusal_code`, `refusal_postcondition`, `ran`, `rom_sha256`, `cycles`, `instructions`, `budget_cycles`, `input_timeline_sha256`, `phase10`, and `termination`. Preserve these rather than replacing them with a single black-screen verdict. [VERIFIED: `runner/run.h:182-239`; enum values and field names are verbatim.]

The native JSON writer emits schema `gamebloke.result/1`, a `claim` containing machine/boot/BIOS/cartridge identity, `input_timeline`, `status`, `reason`, `refusal`, `time`, `phase10`, `raw_video`, and `termination`. The runner's `phase10.frame` reports capture state/reason and frame epoch; `raw_video` is a distinct artifact. Keep loader refusal distinct from a successfully loaded guest that stops or reaches its bound. [VERIFIED: `runner/result.c:1811-1879,1941-2009,1510-1615`]

```json
{
  "schema": "gamebloke.result/1",
  "claim": {
    "machine": "agb",
    "boot": "direct-start",
    "bios_provider": "none",
    "cart": { "kind": "rom-only" }
  },
  "input_timeline": { "kind": "script", "sha256": "..." },
  "phase10": { "frame": { "state": "<native value>", "reason": "<native value>" } }
}
```

The literal schema, claim values, and input-timeline shape above are present verbatim in `runner/result.c:1811-1879`. The phase10 `frame.state` and `frame.reason` are placeholders for the runner's emitted values, not a new enum. [VERIFIED: `runner/result.c:1811-1879,1551-1565`]

The Phase 24 wrapper already binds `manifest_sha256`, `case_id`, private image/input hashes, profile digest, build identity, and cycle budget, then checks the native result against independently supplied expected bindings. Its wrapper result also records `process_exit`, `watchdog_expired`, and `elapsed_ms`. This is a good structural precedent, but the existing receipt has no RetroArch app/configuration or callback/presentation section and is title-scope-specific. [VERIFIED: `scripts/verify-retail-triage-local.py:339-404,1350-1423,1556-1602`]

### Route receipt additions recommended for Phase 28

Keep a private receipt with these groups; these are proposed Phase 28 fields, not current runner fields:

| Group | Bind or report |
|-------|----------------|
| `authority` | Exact local permission/right-basis record reference; exact allowed file path/role; selected host's attempt-specific authorization. Missing or mismatched evidence refuses before content read and process launch. |
| `route` | Private content SHA-256 and byte count after authority passes; attempt ID; fresh-state indicator; profile path/digest and exact profile fields; core source/build identity and hashes for runner and installed Libretro module; BIOS mode; runner input schedule digest and cycle bound; separate host wall-clock/process bound. |
| `retroarch` | Host/app version, OS/architecture, selected module and matching `.info` digest, effective config digest after normalization, relevant video driver and input mapping, and isolated output directories. Store private machine paths only in ignored local evidence. |
| `outcomes` | Separate loader, guest, valid-frame, callback-delivery, presentation, and input-response states. Each state carries evidence reference or a missing/skipped reason. Nest runner output unchanged; don't infer one layer from another. |
| `save_policy` | Explicit forbidden policy and an outcome that remains refused if any save input/read/write is requested or detected. If progress would cross that boundary, record `blocking-human` and stop before access. |

Run the authority checks before reading the `.gba`; once admitted, hash the exact bytes and compare the identity to the private authority binding before invoking the runner. Before RetroArch starts, verify the exact authorized host and that the selected core/config still match the receipt. Hashes bind bytes and artifacts, not permission. [OWNER DECISION: `28-CONTEXT.md`; VERIFIED precedent: `scripts/verify-retail-triage-local.py:758-853,1455-1517`]

### Adapter and host evidence

The adapter has distinct integration sites: `retro_load_game` resets and loads the frontend's in-memory buffer; `retro_run` samples frontend input and eventually calls the registered video callback; `gbl_retro_copy_completed_frame` only copies a complete valid frame. `retro_get_memory_data` returns `NULL` and `retro_get_memory_size` returns `0u`. These source facts support the BIOS-free/ROM-only adapter baseline and show the callback instrumentation point; they do not prove the route has no frontend file activity or that RetroArch displayed the callback. [VERIFIED: `adapters/libretro/gamebloke_libretro.c:235-259,403-539,571-603,625-635`]

`tests/libretro_frontend_test.c` counts callback invocations and complete frames in its synthetic consumer. Reuse that test boundary for callback semantics, but do not substitute it for an actual RetroArch presentation observation. A route-specific receipt needs a callback-delivery observation from the actual adapter execution (for example, minimal one-time adapter telemetry); the app's visible frame and input response remain separate host evidence. [VERIFIED: `tests/libretro_frontend_test.c:85-101,324-356,442-499`; INFERENCE: current adapter call site has no route receipt writer.] 

`prepare-retroarch.py` has `"savefile_directory": "saves"` and writes `config_save_on_exit = "false"` and `history_list_enable = "false"`; it selects `--config` and `-L` and explicitly says it only prepares the command. Phase 27 later measured its normalized config and tied it to a generated diagnostic. For Phase 28, redirect all RetroArch writes to a fresh per-attempt local directory, then record the effective config after any normalization. This isolation is useful evidence hygiene; it is not by itself proof that no save file was opened or written. [VERIFIED: `scripts/prepare-retroarch.py:24-45,225-235,335-352,355-370`; PROJECT OBSERVATION: `.planning/milestones/v8.0-phases/27-permitted-host-retroarch-first-launch/27-LAUNCH-RECEIPT.md`]

## Architecture Patterns

### Recommended data flow

```text
exact-content authority + attempt-specific host authorization
        │ validate before content read or process launch
        ▼
private preflight ── missing/mismatch ──► refused receipt; no read/spawn
        │ admitted
        ├── bounded fresh runner execution ──► loader / guest / frame result
        │                                      (native runner JSON nested)
        └── separate isolated RetroArch execution ─► adapter callback telemetry
                                                   └► visible presentation/input
        ▼
private receipt binds both results to the same route identity and records gaps
```

The runner creates and initializes a new machine for an execution; the adapter also resets before loading a game. Start the two executions independently from fresh state and bind them by identity rather than copying one execution's outcome into the other. [VERIFIED: `runner/run.c:1365-1394`; `adapters/libretro/gamebloke_libretro.c:571-597`]

### Pattern: fail-closed preflight and private attempt receipt

**What:** Validate a strict private manifest/authority record and route tuple before any protected content access. Create a new ignored local attempt directory with restrictive permissions. Refuse if authority, profile, build, schedule, bounds, host, or output binding is absent or mismatched. Validate the generated receipt against an independent expected tuple before calling it evidence. [VERIFIED precedent: `scripts/verify-retail-triage-local.py:195-250,758-853,1350-1423`]

**When:** Before every bounded commercial-content read, runner spawn, RetroArch launch, and replay. [OWNER DECISION: `28-CONTEXT.md`]

**Anti-pattern:** Do not reuse the Phase 24 candidate allowlist as Drill Dozer authority. The current helper's exact allowlist is `mario-kart-super-circuit`, `warioware-inc`, and `hamtaro-ham-ham-heartbreak`; Drill Dozer requires its own scoped authority binding. [VERIFIED: `scripts/verify-retail-triage-local.py:37-45`]

### Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Deterministic bounded guest execution | A second emulator or in-process bespoke execution route | `gamebloke-run` and canonical core | The runner already exposes cycles, instruction count, stop/refusal, input timeline digest, traces, and frame capture. |
| Generic Libretro lifecycle semantics | A fake callback stack or assume the visible frontend proves adapter delivery | Existing adapter and synthetic `libretro_frontend_test` boundary | Keep callback delivery and real app presentation as separate observations. |
| Rights/identity equivalence | Treat a filename, hash, title header, or old Phase 24 manifest as permission | Attempt-specific authority evidence followed by exact-byte identity binding | Identity does not grant rights; Phase 24's fixed roles do not cover this title. |
| Save persistence | Implement SRAM/EEPROM/flash or read a save to get past a prompt | Stop before access and record the required owner gate | Save support is deferred and explicitly unauthorized in this phase. |

**Key insight:** this phase is primarily an evidence and authority-boundary task. A runner result cannot establish callback delivery or presentation; a RetroArch black screen cannot distinguish loader refusal, guest stop, missing frame, callback failure, or frontend display behavior. [OWNER DECISION: `28-CONTEXT.md`; PROJECT OBSERVATION: `.planning/research/v9.0-drill-dozer/SUMMARY.md:54-56,67-73`]

## Common Pitfalls

### 1. Launching on Phase 27 authority

**What goes wrong:** The diagnostic-only host grant is reused for commercial content.  
**How to avoid:** Require a distinct host authorization bound to this commercial attempt before any app launch. Missing authorization leaves the app execution `missing`/`skipped` with a reason or blocked by a human gate.  
**Evidence:** Phase 27 context D-03 limits that phase to the project-generated diagnostic. [PROJECT OBSERVATION: `.planning/milestones/v8.0-phases/27-permitted-host-retroarch-first-launch/27-CONTEXT.md:14-17`]

### 2. Reading content before validating authority

**What goes wrong:** A wrapper hashes or checks a game header before establishing that this exact local content is permitted for the route.  
**How to avoid:** Parse and validate the authority record, exact allowed location/extension, profile, build, schedule, and host grant first; only then read and digest the authorized file. If evidence is absent, refuse without opening the file or spawning either process.  
**Adversarial check:** A synthetic authority record with a wrong title/path/digest binding must not trigger a content read, runner spawn, or RetroArch invocation.

### 3. Treating the old retail helper as title authority

**What goes wrong:** The Phase 24 manifest or candidate IDs are widened to include Drill Dozer, silently transferring a prior route authorization and evidence model.  
**How to avoid:** Reuse its generic-safe techniques but use a Drill Dozer-specific scoped authority record and receipt. Keep Phase 24's candidate-role boundary fixed. [VERIFIED: `scripts/verify-retail-triage-local.py:34-45,523-551`]

### 4. Treating save-directory redirection as zero save access

**What goes wrong:** A private RetroArch save directory is mistaken for a proof that no save file was read or written.  
**How to avoid:** Reject any declared save input before opening it; keep adapter save-memory exports absent; use a fresh isolated output area; verify the synthetic refusal performs no file open/write and no launch. On the actual route, any save-required boundary stops before access and becomes `blocking-human`. [VERIFIED: `adapters/libretro/gamebloke_libretro.c:625-635`; OWNER DECISION: `28-CONTEXT.md`]

### 5. Conflating image, callback, and presentation

**What goes wrong:** A valid runner frame, callback count from the synthetic consumer, or static screen is reported as actual RetroArch rendering.  
**How to avoid:** Report each layer independently. If there is no route-specific callback telemetry, say that observation is missing; do not infer it from the screenshot or image digest. [VERIFIED: `runner/result.c:1510-1615`; `tests/libretro_frontend_test.c:324-356`; INFERENCE: the test consumer and app are separate processes/boundaries.]

### Concise adversarial pass

- A BIOS-free direct-start profile is the accepted baseline, not evidence that Drill Dozer needs no BIOS. Only Drill Dozer's own trace can identify a BIOS-dependent stop; Phase 24's Mario Kart SWI result cannot be transferred. [OWNER DECISION: `28-CONTEXT.md`; PROJECT OBSERVATION: `.planning/research/v9.0-drill-dozer/SUMMARY.md:67-71`]
- The game may reach a save-selection boundary before a useful target. Whether that blocks startup is unknown. Do not try a save file, fabricate a save, or implement backup storage to make the run progress. [PROJECT OBSERVATION: `.planning/research/v9.0-drill-dozer/SUMMARY.md:70-73,140-145`]
- A title-screen image or repeated frame hash does not prove interactive play; stop Phase 28 at the earliest confirmed boundary and carry any checkpoint question into the later phase. [OWNER DECISION: `.planning/REQUIREMENTS.md:13-26`]

## State of the Art

No new framework, dependency, machine profile, or persistence path is warranted by the checked-in code or accepted Phase 28 context. The change should extend the private route evidence around the existing runner/adapter/RetroArch stack. [OWNER DECISION: `28-CONTEXT.md`; PROJECT OBSERVATION: `.planning/research/v9.0-drill-dozer/SUMMARY.md:16-26`]

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| — | None promoted to an assumption. No current Drill Dozer content or host authority is asserted. Missing runtime evidence is handled by explicit refusal or missing-observation states below. | — | — |

## Open Questions (RESOLVED)

These planning questions are closed by the fail-closed implementation decisions below. Their current external facts remain unverified; the plans do not invent permission or treat the unknowns as successful observations.

1. **What exact private record proves Drill Dozer content permission and its documented rights basis before any content read?**
   - What we know: a digest establishes identity only; the authority must be exact-content and local-only.
   - Resolved decision: only an independently documented, exact-content record that states its source, rights basis, and permitted local use can admit a later attempt. The inspected Phase 24 manifest covers three other titles and grants no Drill Dozer scope. Phase 28 first checks authorized metadata; if no matching record exists, it records `blocked-before-launch` and performs no path metadata or byte access. This pass does not claim that such a record exists.
2. **Which host is authorized for this commercial attempt, and how is the grant bound to the effective RetroArch app/core/config?**
   - What we know: Phase 27 documented a macOS arm64 RetroArch 1.22.2 launch of a generated diagnostic only.
   - Resolved decision: Phase 27's grant is out of scope for this commercial attempt. A later route requires an exact host grant, installed app/module identity, and effective configuration binding; missing, stale, or unsupported evidence blocks launch. This pass does not claim a Phase 28 host grant exists.
3. **What exact bounded execution policy should the first attempt use?**
   - What we know: `gamebloke-run` has a master-cycle budget; the frontend runs through repeated `retro_run` calls.
   - Resolved decision: no live Drill Dozer execution is currently authorized, so no numeric commercial bound is authorized or presented as title-specific. Synthetic tests use explicit small bounds. If an exact eligible attempt becomes possible, its runner master-cycle cap, host frame/input schedule, and independent process/wall watchdog must be written into that attempt's private contract and approved at the exact-attempt owner gate; otherwise it remains blocked. Phase 24's title-specific budget is not reused.
4. **How will callback delivery be captured in the actual RetroArch execution without conflating it with presentation?**
   - What we know: the adapter invokes the callback when registered; the synthetic consumer counts callback shape and complete frames.
   - Resolved decision: add minimal identity-free telemetry only at the real adapter callback boundary and verify it with the generated installed-consumer path. In any later commercial report, keep frame validity, callback delivery, visible presentation, and input response independent. Synthetic callback telemetry cannot fill an actual app observation; an unavailable source stays explicitly missing.
5. **Would the intended startup target cross a save boundary?**
   - What we know: the title's save flow is documented in the v9 research; `agb` is ROM-only and the route is forbidden from accessing saves.
   - Resolved decision: the startup trace is not yet available, and no save boundary is inferred. Enforce zero save reads/writes with synthetic refusal and host-policy controls. If evidence shows the target requires persistent backup data, stop before any save-path filesystem operation, retain a `blocking-human` gate, and leave checkpoint completion unclaimed.

The question marks above identify the original planning prompts, not outstanding work. Their answers define either an implementation contract or a fail-closed owner gate. The presence of an applicable unknown runtime fact does not permit route execution.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Gamebloke deterministic runner | Guest-boundary evidence | In repo; current executable/build identity must be checked during implementation | Build-specific | Build from existing project lane |
| Gamebloke Libretro module | Installed frontend route | Phase 27 receipt records the generated-diagnostic module install; Phase 28 artifact identity must be checked again | Phase 28 build unknown | Rebuild/install in isolated task prefix |
| RetroArch | Visible host route | Recorded available on the Phase 27 host | 1.22.2 in Phase 27; current attempt authorization unknown | Do not launch until host is authorized |
| Exact Drill Dozer local content authority | Any commercial content read | Not established in this research pass; no content or private authority file was inspected | — | Refuse before content read; human decision if missing |

The Phase 27 availability observation does not authorize a Phase 28 launch. [PROJECT OBSERVATION: `.planning/milestones/v8.0-phases/27-permitted-host-retroarch-first-launch/27-LAUNCH-RECEIPT.md`; OWNER DECISION: `28-CONTEXT.md`]

## Validation Architecture

Nyquist validation is enabled in `.planning/config.json` (`"nyquist_validation": true`). The project-configured fast command is `sh scripts/verify-phase12-fast.sh`; this research did not run it or any test. [VERIFIED: `.planning/config.json:25,56`]

| Behavior | Test direction | Safe boundary |
|----------|----------------|---------------|
| Missing/mismatched content or host authority refuses before access | Synthetic manifest/authority mutations; instrument file reads and process spawn with sentinels; assert no ROM read and no runner/RetroArch invocation | Generated fixture and temporary private test root only |
| Save access is refused | Supply a synthetic `.sav` path as untrusted metadata; instrument file open/write and assert none occur, plus no process-start sentinel | Never create or open any real save file |
| Receipt cannot claim a different route/result | Mutate expected route identity, build/profile digest, bounds, native result, and per-layer state; require validator failure | Synthetic JSON/native results only |
| Runner preserves admission/progress/frame distinction | Exercise existing runner result contract using generated synthetic content; check refusal, guest stop/bound, `phase10.frame`, and raw-frame artifact independently | Existing synthetic runner fixtures only |
| Libretro callback outcome is separate from app presentation | Extend/use synthetic `libretro_frontend_test` callback counters; separately record actual RetroArch presentation only under a valid host/content grant | No commercial content in CTest/public CI |

Nearby infrastructure includes the `runner.result_contract` CTest boundary and `tests/retail_triage_local_test.py` synthetic tests. The latter uses a `runner-started` sentinel to assert a refusal occurs before spawn, and its path test uses a save-like input path without opening a real save. Reuse these ideas but keep all new Phase 28 test input synthetic and do not register recurring CI work unless it protects a distinct ongoing failure class. [VERIFIED: `tests/core.cmake:32`; `tests/retail_triage_local_test.py:288-326,418-479`; PROJECT CONSTRAINT: `AGENTS.md`]

## Security Domain

Security enforcement is enabled with ASVS level 1; the config values are `"security_enforcement": true` and `"security_asvs_level": 1`. [VERIFIED: `.planning/config.json:49-50`]

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No remote user authentication in this local route; do not invent an account system. |
| V3 Session Management | no | No network session is part of the route. |
| V4 Access Control | yes | Require exact content and attempt-specific host authorization before reading or launching; save access is denied by default. |
| V5 Input Validation | yes | Strictly validate manifest schema, path containment/extension, expected identity, profile/build/config bindings, and execution bounds before side effects. |
| V6 Cryptography | limited | Use existing SHA-256 implementation for artifact identity/binding; never treat a digest as permission or roll a new crypto scheme. |

### Known Threat Patterns

| Pattern | STRIDE | Mitigation |
|---------|--------|------------|
| Stale or forged authority/receipt/config points at another title, core, or host | Tampering | Compare against independently established expected bindings; validate immediately before each read/process launch; fail closed. |
| Manifest path traversal, symlink alias, or save path presented as ordinary input | Tampering / Elevation of privilege | Enforce allowed direct `.gba` route and private schedule/output roots; reject save-like paths before opening; use no-follow/contained paths. |
| Commercial digest, trace, or captures leak to Git/public CI | Information disclosure | Keep content identity and evidence in ignored, restrictive local storage; exclude from commits, upload and public CI. |
| RetroArch normalizes or inherits another configuration/core | Tampering | Isolate task config; record post-normalization effective config, explicitly selected module, metadata and app identity. |
| Save write occurs despite save boundary | Tampering / Information disclosure | Keep save access disabled, direct all host writable paths to fresh isolated storage, inspect/deny attempted writes in synthetic checks, and stop at the boundary. |

## Sources

### Primary project sources

- `28-CONTEXT.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md` — locked Phase 28 scope and requirements.
- `profiles/agb.json` — current profile source of truth.
- `runner/run.h`, `runner/run.c`, `runner/result.c` — runner options, machine observations, and result schema.
- `scripts/verify-retail-triage-local.py`, `tests/retail_triage_local_test.py` — Phase 24 private receipt and synthetic fail-before-spawn patterns; title authorization is not transferable.
- `adapters/libretro/gamebloke_libretro.c`, `tests/libretro_frontend_test.c` — callback and in-memory loading integration points.
- `scripts/prepare-retroarch.py` and Phase 27 context/receipt — isolated app config and diagnostic-only host evidence.
- `.planning/research/v9.0-drill-dozer/SUMMARY.md` — milestone decision, existing stack, and route unknowns.
- `AGENTS.md` — project rights, verification, private-evidence, and accuracy-claim constraints.

## Metadata

**Confidence breakdown:**
- Existing runner/adapter fields: HIGH — read from current source this session.
- Private route receipt integration: MEDIUM — Phase 24 supplies a test-backed structural precedent but not Drill Dozer authority or frontend fields.
- Drill Dozer startup/save/BIOS behavior and current attempt authority: LOW/UNKNOWN — no content, BIOS, save, or commercial launch was inspected or performed.

**Research date:** 2026-12-01  
**Valid until:** Recheck source fields if runner/adapter or Phase 28 authority changes; route-specific evidence remains valid only for its recorded content/build/profile/host tuple.
