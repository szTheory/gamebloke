# Phase 44: Golden Sun Stop Attribution - Context

**Gathered:** 2026-12-06
**Status:** Ready for planning

<domain>
## Phase Boundary

A local-only run of the owner's Golden Sun file (`Golden Sun (USA, Europe).gba`, regular `.gba` directly inside `private/owner-roms/gameplay-test/`) under the existing owner authorization (BIOS-none `agb` profile, no BIOS file, no save files, host-prevented save access established BEFORE launch) reports four separate observations: loader admission, guest stop reason, valid-frame status, and presentation. The record names the first SWI number (or other stop) and any save-device access, with exact build and profile, and a decision note lists the options this evidence opens for the owner's deferred G4 decision. No BIOS or HLE code; no game bytes, BIOS, saves, raw traces or absolute paths in source control or CI. If host-enforced save denial cannot be established before launch, the run is recorded as blocked instead of executed.

</domain>

<decisions>
## Implementation Decisions

### Decided autonomously
- [Subject] Q: "Which file?" -> Selected: "Golden Sun (USA, Europe).gba only; The Lost Age is not run" - roadmap names the owner's Golden Sun black screen; one title bounds scope
- [Host] Q: "How is host-enforced save denial established (sandbox-exec was refused in v9)?" -> Selected: "A task-named Docker container (gamebloke-golden-sun-*): rootfs read-only, no network, no writable mounts, only the single .gba bind-mounted read-only, with a pre-launch negative control proving a write to the mount and to rootfs fails; if Docker or the control is unavailable the run is recorded blocked" - local daemon only, nothing uploaded; the container image holds no game bytes
- [Driver] Q: "How is the run observed?" -> Selected: "Headless in-process runner (no Libretro frontend, no RetroArch), built for Linux in the pinned container lane or the existing diagnostics tooling; existing headless runner or a small additive driver reporting JSON: admission result, stop reason, first SWI number and PC, cycles, instructions, frame validity, any save-device (SRAM/Flash/EEPROM) access attempt by guest bus address" - presentation cannot be observed headless
- [Presentation] Q: "How is presentation reported?" -> Selected: "Recorded as not-observed with the reason (headless, no frontend); the owner's black screen is cited as an owner observation, not a measurement" - keeps observations separate
- [Evidence] Q: "Where does raw evidence live?" -> Selected: "Ignored private/ storage; the tracked decision note holds only symbols, numbers, digests and the exact build/profile identity, no paths or game bytes" - hygiene and rights rules
- [Record] Q: "Record format?" -> Selected: "44-TRACE.md with machine-checkable header validated by a hermetic CI unit test, plus 44-G4-OPTIONS.md decision note; validator refuses forbidden claims and home paths" - mirrors Phase 43 pattern
- [Boundary] Q: "Any code in src/?" -> Selected: "No BIOS/HLE/SWI behavior change; at most an additive read-only reporting hook in the driver; existing stop reasons (e.g. no-bios-swi) are reported as-is" - TRACE-03
- [O] 2026-12-06 owner decision (AskUserQuestion): the Docker container with decoy-proven write/network negative controls (proven on a decoy file BEFORE the real ROM is mounted) and a 64 MiB memory-only /scratch tmpfs for the runner trace file counts as host-enforced save denial for this run. The run is recorded blocked if Docker is unavailable or any control fails. Only `Golden Sun (USA, Europe).gba` is used; the task image and containers are deleted afterwards and the deletion is recorded. This does not widen any other authorization (no BIOS, no save files, no Lost Age, no public CI, no commit or upload of game bytes).
- [Research amendment] Q: "Primary observation path?" -> Selected: "Existing gamebloke-run JSON for admission/stop/cycles/frame validity plus --trace-mask 4 (exception trace) for the first SWI PC and number (Thumb opcode <= 0xFFFF number & 0xFF, ARM number & 0xFFFFFF); no retail-triage helper reuse (bound to three enrolled roles)" - no code change for the base observation
- [Research amendment] Q: "Conditional driver?" -> Selected: "A separate read-only driver modelled on tests/witness/rkanoid_measure.c is added only if attempt 1 overflows the 65,536-record trace or a non-SWI stop needs a PC; it touches neither src/ nor the runner JSON schema" - gated on evidence
- [Research amendment] Q: "Backup-media claim wording?" -> Selected: "Findings read 'none observed up to the first stop or trace record N', never 'the game does not use a save device'; SRAM/Flash shows as UNMAPPED outcome, EEPROM only by address range/DMA origin" - trace limits
- [Research amendment] Q: "Valid-frame wording?" -> Selected: "Reported as the Gamebloke capture contract (phase10.frame), never as presentation or black screen" - separate observations
- [Research amendment 2, plan check] Q: "Build context shape?" -> Selected: "A clean-tree full-history snapshot made by git clone --no-hardlinks of the local repository into a task temporary directory (committed objects only, so ignored private/ cannot enter), the same technique scripts/linux-lane.sh uses, passed to docker build as the context directory; this replaces the literal 'git archive HEAD' wording of the entry below because cmake --preset ci runs gbl_ci_preflight, which needs git history and producer ancestry (git archive has no .git and fails with git-history-unavailable). Routine reversible agent decision; CMake files and linux-lane.sh stay unedited."
- [Research amendment] Q: "Container build and identity?" -> Selected: "Build from tracked files only (a clean-tree clone snapshot, see the entry above, into docker build), record commit, base image digest, binary sha256, compiler versions; macOS vs container parity control on synthetic ARM and Thumb SWI ROMs; do not edit scripts/linux-lane.sh; create then inspect then start the container so configuration is proven before any process runs; use --mount with CSV-quoted src for the comma in the file name; a 0600 ROM unreadable by the container uid is a distinct blocked reason" - research findings

### Claude's Discretion
File and field names follow Phase 41/43 harness conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- runner/ and frontends/terminal: headless runner and stop reasons (`no-bios-swi` for every SWI/IRQ under `agb`)
- scripts/linux-lane.sh and Docker lanes for Linux builds
- docs/retail-triage.md: owner-approved local retail procedure, binding rules, no-save requirement
- tests/gates/phase43_profile.py and phase41_measure.py: receipt/validator/hermetic-test patterns

### Established Patterns
- Private manifests/bindings under private/owner-roms (do not print values)
- Fail-closed pre-launch blocker when host save denial is unproven

### Integration Points
- tests/ci_gates.cmake + tests/inventory/ci.txt (one hermetic unit test row, allowed LIVE_UNCHECKED precedent)

</code_context>

<specifics>
## Specific Ideas

The owner's Golden Sun black screen is an observation with no traced cause. Do not touch the Lost Age file, BIOS, or any save file.

</specifics>

<deferred>
## Deferred Ideas

- BIOS-less SWI/HLE (G4), backup media: owner decision after the options note
- RetroArch presentation of Golden Sun

</deferred>
