# Phase 44: Golden Sun Stop Attribution - Research

**Researched:** 2026-12-06
**Domain:** Local-only, owner-authorized headless trace of one commercial GBA file under the `agb` BIOS-none profile, with container-enforced save denial and a hermetic record validator
**Confidence:** HIGH on repo mechanics (runner, trace, CI registration traps); MEDIUM on Docker semantics (documented, not yet exercised with a container); the "host-enforced" judgment is an owner call (see Open Questions)

No game bytes, BIOS, save files, subdirectory listings or owner ROM reads occurred during this research. The only runner execution used a 512-byte synthetic ROM generated in the session scratch directory.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- [Subject] Q: "Which file?" -> Selected: "Golden Sun (USA, Europe).gba only; The Lost Age is not run" - roadmap names the owner's Golden Sun black screen; one title bounds scope
- [Host] Q: "How is host-enforced save denial established (sandbox-exec was refused in v9)?" -> Selected: "A task-named Docker container (gamebloke-golden-sun-*): rootfs read-only, no network, no writable mounts, only the single .gba bind-mounted read-only, with a pre-launch negative control proving a write to the mount and to rootfs fails; if Docker or the control is unavailable the run is recorded blocked" - local daemon only, nothing uploaded; the container image holds no game bytes
- [Driver] Q: "How is the run observed?" -> Selected: "Headless in-process runner (no Libretro frontend, no RetroArch), built for Linux in the pinned container lane or the existing diagnostics tooling; existing headless runner or a small additive driver reporting JSON: admission result, stop reason, first SWI number and PC, cycles, instructions, frame validity, any save-device (SRAM/Flash/EEPROM) access attempt by guest bus address" - presentation cannot be observed headless
- [Presentation] Q: "How is presentation reported?" -> Selected: "Recorded as not-observed with the reason (headless, no frontend); the owner's black screen is cited as an owner observation, not a measurement" - keeps observations separate
- [Evidence] Q: "Where does raw evidence live?" -> Selected: "Ignored private/ storage; the tracked decision note holds only symbols, numbers, digests and the exact build/profile identity, no paths or game bytes" - hygiene and rights rules
- [Record] Q: "Record format?" -> Selected: "44-TRACE.md with machine-checkable header validated by a hermetic CI unit test, plus 44-G4-OPTIONS.md decision note; validator refuses forbidden claims and home paths" - mirrors Phase 43 pattern
- [Boundary] Q: "Any code in src/?" -> Selected: "No BIOS/HLE/SWI behavior change; at most an additive read-only reporting hook in the driver; existing stop reasons (e.g. no-bios-swi) are reported as-is" - TRACE-03

### Claude's Discretion
File and field names follow Phase 41/43 harness conventions.

### Deferred Ideas (OUT OF SCOPE)
- BIOS-less SWI/HLE (G4), backup media: owner decision after the options note
- RetroArch presentation of Golden Sun

Specifics (CONTEXT): The owner's Golden Sun black screen is an observation with no traced cause. Do not touch the Lost Age file, BIOS, or any save file.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TRACE-01 | Local run reports loader admission, guest stop reason, valid-frame status and presentation separately, under BIOS-none, no saves, host-prevented save access | `gamebloke-run` already emits each of the first three as separate JSON fields (Pattern 1); presentation is recorded `not-observed`; Docker lane with decoy negative controls and create-then-inspect-then-start gives pre-launch save denial (Pattern 2) |
| TRACE-02 | Record names the first SWI number (or other stop) and any save-device access, with exact build and profile | Exception-only trace record carries SWI instruction address and opcode; ARM/Thumb decode rule below; backup/EEPROM accesses detectable from a bus+DMA trace with a defined capacity limit and a conditional additive driver (Pattern 3); build identity = commit + image digest + binary sha256 + JSON `claim` block |
| TRACE-03 | Decision note lists options the evidence opens for G4; no BIOS or HLE code | Outcome-class taxonomy (Pattern 6); no change to `src/` BIOS/SWI behavior; validator refuses decision language in the options note |
</phase_requirements>

## Summary

The repo already contains everything needed to observe the stop. `gamebloke-run` loads any regular `.gba` of 0xC0 to 32 MiB with an even length, runs it under `agb`/`direct-start`/BIOS none/`rom-only`, and prints one JSON result with separate fields for admission (`status`, `refusal`, `fixture.ran`, `fixture.rom_sha256`), guest stop (`reason`, `termination`, `time.cycles`, `time.instructions`), and frame validity (`phase10.frame.state`/`reason`). It never opens a save path: the only files it opens are the ROM, an optional input script, and explicitly requested output paths. An exception-only trace (`--trace-mask 4`) records the SWI instruction address and raw opcode, from which the SWI number is decoded. Nothing in `src/` needs to change for the base observation.

Two gaps need deliberate handling. (1) Backup-media access: the core leaves `0x0E000000-0x0FFFFFFF` unmapped (reads return the open-bus latch with outcome `UNMAPPED`), so an SRAM/Flash probe is visible only in a bus trace, and the bus trace is capped at 65,536 records and fails the run with `trace-output-full` beyond that. The first no-BIOS SWI stop likely occurs early, so the cap is probably adequate, but if it is not, the smallest additive change is a separate read-only driver that drains the trace per unit (the public `gbl_cpu_run` API supports this). (2) Non-exception stops (`unsupported-instruction`, `bus-error`) report no PC in the runner JSON.

For save denial, a Docker container is technically sound and available on this host (`docker version` returned client and server 29.5.2, linux/arm64, context `desktop-linux`). The pinned `ubuntu:26.04@sha256:6a06...` image used by `scripts/linux-lane.sh` is not in the local image list, so a pull is needed. The recommended design builds a task image from a clean-tree clone snapshot (committed objects only, so it cannot hold game bytes), inspects a created-but-unstarted container, runs the negative controls against a decoy file with identical flags, and only then starts the real container. It leaves one memory-only scratch tmpfs for the trace file, which is a small deviation from "no writable mounts" that the owner should be told about.

**Primary recommendation:** Use `gamebloke-run` unmodified, built for Linux from a clean-tree clone snapshot in the pinned Ubuntu image, run in three fresh read-only/no-network containers (baseline, exception trace, bus+DMA+exception trace) after a decoy-based control gate; add a stand-alone read-only driver only if the bus trace overflows or a non-exception stop needs a PC.

## Project Constraints (from CLAUDE.md and AGENTS.md)

- Read root `AGENTS.md`; `.planning/bootstrap/` is dated input only. Project-owned GSD records hold decisions. [VERIFIED: `.claude/CLAUDE.md`]
- Local owner authorization (binding): regular `.gba` files directly inside `private/owner-roms/gameplay-test/`; do not inspect subdirectories or other extensions (including `.agb`); no BIOS or save files; no public CI; never commit or upload game bytes; use the BIOS-none profile; "do not read or write save files; prove the selected host prevents save access before launching. If that cannot be established, keep the test blocked." (owner clarification 2026-12-02). [VERIFIED: AGENTS.md "Owner-authorized local content"]
- `gba_bios.bin` authorization (2026-11-30) is file-identity/runtime-input only; it "does not change the current `agb` profile, authorize BIOS support/profile implementation, or clear G4's separate gate on authored BIOS-stub code". Phase 44 must not use it. [VERIFIED: AGENTS.md]
- Commercial-compat evidence: report loader admission, guest progress or stop reason, valid-frame status, and frontend presentation separately; a black screen is an observation. Advance from the first confirmed blocker. [VERIFIED: AGENTS.md "Commercial compatibility evidence"]
- Docker/act resources: task-owned names `gamebloke-<task>-`, project/task labels, remove only own resources afterwards, no broad prune, record anything intentionally kept. [VERIFIED: AGENTS.md "Verification, CI, and releases"]
- When a tool is missing on the host, prefer a pinned Docker lane. [VERIFIED: AGENTS.md]
- Give gates a meaningful negative control; missing and skipped checks must be visible. Keep human gates as `blocking-human`. [VERIFIED: AGENTS.md]
- Pass `--ws=libretro-session-throughput` to gsd-tools; never export `GSD_WS`; run Python as `python -B`. [VERIFIED: orchestrator brief]
- Do not claim hardware accuracy or broad compatibility from a boot, hash or stop. [VERIFIED: AGENTS.md]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Guest execution, stop classification | Core (`src/`, unchanged) | Runner (`runner/`) | Core owns CPU/bus/stop; runner serializes it |
| Admission, stop, frame-state report | Runner JSON (`gamebloke-run`) | Host helper parses it | Runner already emits these as separate fields |
| SWI number / ARM-vs-Thumb decode | Host helper (Python, post-process of exception trace) | Validator recomputes | Decode is pure arithmetic on a recorded opcode; no core change |
| Backup-region access detection | Bus+DMA trace (runner) | Optional stand-alone driver | Core has no save device; only the trace sees `0x0D`-`0x0F` addresses |
| Save denial | Container sandbox (Docker kernel/VM) | Runner structure (opens no save path) | Defense in depth: kernel enforces, code never tries |
| Evidence storage | Ignored `private/` | Tracked 44-TRACE.md holds symbols/digests/numbers only | Rights and hygiene rules |
| Record validation | Hermetic Python unit test in CI | Local-only `run` subcommand | Mirrors Phase 43 split of private-dependent vs private-free commands |
| Presentation | Not observed | Owner observation cited | Headless; RetroArch presentation is deferred |

## Standard Stack

### Core
| Component | Version | Purpose | Why Standard |
|-----------|---------|---------|--------------|
| `gamebloke-run` (target of preset `ci`, Release) | project HEAD; `--version` prints `gamebloke-run 0.0.0` | Headless runner and JSON reporter | Existing, tested, `agb`/direct-start/BIOS none, opens no save path [VERIFIED: runner/run.c:440, runner/main.c; sample run this session] |
| Docker Engine | 29.5.2 (client and server), linux/arm64, context `desktop-linux` | Host-enforced sandbox | Reachable on this host [VERIFIED: `docker version` this session] |
| `ubuntu:26.04@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c` | pinned 2026-11-10 | Base for build and run stages | Same pin as `scripts/linux-lane.sh` [VERIFIED: scripts/linux-lane.sh:20]; not present locally (only `ubuntu:24.04`), so a pull is required |
| Python stdlib (`unittest`, `json`, `subprocess`, `re`) | host Python 3 | Helper, validator, tests | House style; no third-party packages [VERIFIED: tests/gates/phase43_profile.py imports] |

### Supporting
| Component | Purpose | When to Use |
|-----------|---------|-------------|
| `tests/gates/phase35_benchmark.py` helpers (`read_regular`, `run_bounded`, `sha_file`, `strict_json_bytes`, `atomic_write_private_file`) | Private file IO, bounded subprocess, strict JSON | Import, never copy (Phase 43 precedent) [VERIFIED: phase43_profile.py:31-34] |
| `scripts/hygiene.sh --tree` | Rejects home paths, emails, credentials in tracked files | After writing any tracked record [VERIFIED: scripts/hygiene.sh] |
| Stub `docker` shell script (pattern of `tests/gates/linux_snapshot_docker.sh`) | Offline witness for the argv the helper builds | Hermetic tests of the container-launch path [VERIFIED: file read this session] |
| `tests/witness/rkanoid_measure.c` + `tests/diagnostics.cmake` | Template for a small stand-alone driver linking `gamebloke_core` | Only if the conditional driver is triggered (Pattern 3) [VERIFIED: tests/diagnostics.cmake:160-164] |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New helper in `tests/gates/phase44_trace.py` | `scripts/verify-retail-triage-local.py` | Retail helper is bound to three enrolled roles, a private manifest and bindings file, and refuses any other title; reuse patterns, not the tool |
| clone snapshot into `docker build` | Extend `scripts/linux-lane.sh` with a new preset | Editing linux-lane risks its stub-docker test (`linux_snapshot.cmake` expects exact `create` arguments and a `gamebloke-linux-lane-ci-*` name) |
| Memory tmpfs scratch for the trace file | No writable location, with an additive driver that prints everything to stdout | Strictest reading of "no writable mounts", more new code; see Open Question 1 |
| `docker run` | `docker create` + `docker inspect` + `docker start -a` | Create/inspect/start proves the real container's configuration before any process runs; use it |

**Installation:** none. Local tooling only: Docker (present), CMake and a C compiler inside the container via apt exactly as `scripts/linux-lane.sh` does.

**Version verification:** Docker verified this session. Ubuntu package versions float inside the pinned base; record `cmake --version`, `gcc --version`, and the binary sha256 at build time rather than pinning apt versions (same stance as linux-lane).

## Package Legitimacy Audit

No external packages are installed by this phase beyond Ubuntu archive packages (`gcc`, `cmake`, `ninja-build`, `make`, `python3`, `git`, `ca-certificates`, `curl`, `libc6-dev`) that `scripts/linux-lane.sh` already installs from the pinned Ubuntu base. No npm, PyPI or crates packages. The slopcheck seam was not run because there is nothing to check. [VERIFIED: scripts/linux-lane.sh:86-92]

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 host (macOS, Docker Desktop VM)                        container (task-named)
 ---------------------------------------------         --------------------------------------------
 tests/gates/phase44_trace.py  `run`
   |
   |-1 preflight: clean tree, HEAD sha, docker reachable, ROM path is a regular file (stat only)
   |-2 build:  git clone snapshot -> docker build  --> image gamebloke-golden-sun-runner:<sha12>
   |           (stage 1 apt+cmake builds gamebloke-run; stage 2 = pinned base + binary + controls)
   |-3 controls (DECOY file, same argv vector, different mount source):
   |      create -> inspect HostConfig -> start: write to rootfs / mount / sibling name / network FAIL
   |      positive: decoy ROM read OK, synthetic SWI ROM -> no-bios-swi (ARM and Thumb)
   |      any failure --> record outcome=blocked(reason), STOP, never mount the real ROM
   |-4 real attempts (fresh container each, argv identical to controls except mount source):
   |      create -> inspect -> start -a      ROM at /rom/in.gba (ro bind), scratch tmpfs, no net
   |         attempt 1: gamebloke-run --rom /rom/in.gba --frames 120                       (baseline)
   |         attempt 2: ... --trace-mask 4  --trace-capacity 64   --trace-output /scratch/t.jsonl
   |         attempt 3: ... --trace-mask 14 --trace-capacity 65536 --trace-output /scratch/t.jsonl
   |         each: JSON result on stdout, then trace dumped to stdout by the wrapper, container removed
   |-5 parse: admission / stop / frame / swi decode / backup-region scan; cross-attempt equality check
   |-6 write raw evidence to private/phase44-golden-sun/ (ignored)
   '-7 render tracked 44-TRACE.md (header + tables) ; validator `validate-record` recomputes
```

### Recommended Project Structure
```
tests/gates/phase44_trace.py          # helper: build, controls, run, parse, render, validate-record, validate-options
tests/gates/test_phase44_trace.py     # hermetic unit tests (+ registration/inventory checks)
tests/gates/phase44_docker_stub.sh    # offline docker witness (pattern of linux_snapshot_docker.sh)
scripts/golden-sun/Dockerfile         # two-stage build (tracked, no game bytes)
.planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/
    44-TRACE.md  44-G4-OPTIONS.md  44-VALIDATION.md  ...
private/phase44-golden-sun/           # ignored: raw JSON, traces, control logs (never tracked)
```

### Pattern 1: What the runner already reports (no code change)

Command (inside container): `gamebloke-run --rom /rom/in.gba --frames 120 [--trace-mask M --trace-capacity N --trace-output P]`. Flags verified from `runner/main.c:676-757`; `--rom` and one of `--cycles`/`--frames` are required; `--frames` multiplies by `GBL_RUNNER_FRAME_CYCLES` = 280896. No `--fixture` is needed (omitting it is valid; `fixture.id` is null). [VERIFIED: runner/main.c:676-757, runner/run.h:14-17]

Real output keys from this session's synthetic ARM SWI ROM: top-level `schema, fixture, status, reason, refusal, claim, disputes, labels, limits, semantic, time, timer0, phase8, phase9, phase10, raw_video, audio, termination, trace`. Observation mapping:

| Observation | JSON source | Values seen / possible |
|---|---|---|
| Loader admission | `refusal` (null when admitted), `status`, `reason`, `fixture.ran`, `fixture.rom_sha256` | Admitted: `refusal: null`, `fixture.ran: true`. Refused: `status: "REFUSED"`, reason `rom-refused-by-loader`, `rom-too-short`, `rom-too-large`, `rom-odd-length`, `rom-empty`. Open failure: `MISSING` `rom-file-not-found`, `HARNESS_FAIL` `rom-open-failed` [VERIFIED: runner/run.c:440-520, 1392-1412] |
| Guest stop | `status` (`GUEST_STOP`), `reason`, `termination` | `no-bios-swi`, `no-bios-irq`, `no-bios-undefined`, `no-bios-data-abort`, `no-bios-prefetch-abort`, `no-bios-reset`, `no-bios-fiq`, `no-bios-coprocessor`, `stop-requested`, `halt-deadlock`, `unsupported-instruction`, `unpredictable-instruction`, `later-architecture-instruction`, `undefined-instruction`, `bus-error`, `counter-overflow`, `internal-error`; budget exhausted: `TIMEOUT` / `cycle-budget` / termination `timeout` [VERIFIED: runner/run.c:1011-1062, 1498, 1630-1650] |
| Cycles and instructions | `time.cycles`, `time.instructions` (decimal strings), `time.budget_cycles` | sample: `"15"`, `"1"`, `"561792"` |
| Frame validity | `phase10.frame.state` (`invalid`/`incomplete`/`valid`) and `.reason` (`none`, `incomplete`, `unsupported-mode`, `bg2-disabled`, `forced-blank`, `unsupported-obj-control`, `window-enabled`, `effect-enabled`, `bg2-transform-unmodeled`) | sample: `incomplete`/`incomplete` [VERIFIED: runner/result.c:1482-1505, sample run] |
| Profile identity | `claim` block | `{"machine":"agb","boot":"direct-start","bios_provider":"none","cart":{"kind":"rom-only","rom_sha256":...}}`; `phase10.profile_version` = 16 (`GBL_RUNNER_PROFILE_VERSION`) [VERIFIED: runner/result.c:1821-1850, runner/run.h:14] |
| Last exception kind | `phase8.last_exception` (`"swi"` in sample) | kind only; no PC, no opcode |

Caveats the record must state: (a) The loader admits any image that passes size/evenness checks; header logo/checksum diagnostics are computed (`gbl_rom_diagnostics`) but not printed by the runner, so "admitted" means only that size checks passed [VERIFIED: src/loader.c:79-130, runner/result.c grep]. (b) `phase10.frame.state` describes the Gamebloke raw-capture contract (supported controls, raw BGR555 frame), so `invalid` with `unsupported-mode` does not mean "black"; it must not be relabeled as presentation. (c) The runner's `claim.cart.kind` is `rom-only` and the doc lists backup storage as unmodeled [VERIFIED: docs/profile-agb.md "Cartridge"].

### Pattern 2: Decode the first stop (SWI number, PC, ARM vs Thumb)

The exception-only trace (`--trace-mask 4`) emits one record per exception unit, with `instruction_address` = address of the SWI instruction and `opcode` = the raw opcode, written at `src/cpu.c:5236-5240`. Sample line from this session (ARM `swi 0x0B0000`): `{"sequence":"2","guest_cycle":"14","category":4,"instruction_address":"0x08000000","opcode":"0xef0b0000",...,"exception_kind":3}`. Repo tests use `0xEFABCDEF` for ARM and `0x0000DFA5` for Thumb, and the runner matches Thumb SWI 0x0B as `opcode == 0x0000DF0B` [VERIFIED: tests/runner_test.c:247-248, runner/run.c:561-565]. Decode rule for the helper and validator:

- `exception_kind == 3` (`GBL_EXCEPTION_SWI`) [VERIFIED: include/gamebloke/gamebloke.h:639-649].
- Thumb when `opcode <= 0xFFFF` (form `0x0000DFnn`): number = `opcode & 0xFF`. ARM otherwise (`0xcFnnnnnn`): number = `opcode & 0x00FFFFFF`. The ARM comment field is 24 bits; many GBA ARM callers place the call number in bits 23:16, so the record should print the full 24-bit comment and a note that the conventional service index is `comment >> 16` for ARM and `comment` for Thumb [ASSUMED: GBATEK convention; not verified this session].
- Do not name the BIOS service ("CpuSet", "VBlankIntrWait") in the record. The retail doc already refuses to qualify the service name from the number alone. [VERIFIED: docs/retail-triage.md "capture-swi-context"]
- `--capture-swi-context` is hard-wired to Thumb 0x0B and the retail helper's primary case; do not use it.
- First exception record = the stop for SWI because BIOS-none stops on entry; record `instruction_address` as `pc_of_stop`.
- Non-SWI stops (`unsupported-instruction`, `bus-error`, etc.) produce no exception record and no PC in the JSON. For these, the base design reports reason, cycles and instructions only; a PC requires an instruction trace (`--trace-mask 1`, last record, only if under 65,536 records) or the conditional driver.

### Pattern 3: Backup-media (SRAM/Flash/EEPROM) access observation

- `0x0E000000-0x0FFFFFFF` is unmapped in this profile: reads return the saved latch with outcome `UNMAPPED`, writes ignored; "backup memory has no device implementation" [VERIFIED: docs/bus-api.md:108; src/bus.c:101-104 returns `GBL_BUS_REGION_UNMAPPED` outside `0x08000000-0x0DFFFFFF`]. Bus outcome code 6 = `GBL_BUS_OUTCOME_UNMAPPED` [VERIFIED: include/gamebloke/gamebloke.h:438].
- EEPROM sits in the ROM window (`0x0D000000` region for images up to 16 MiB). The core treats `0x0C000000-0x0DFFFFFF` as ROM mirrors, so an EEPROM probe is indistinguishable from a ROM read by `bus_outcome` and must be flagged by address range and by access origin (data access or DMA, not instruction fetch) [VERIFIED: src/bus.c:101-102, 117-118 for the region split; EEPROM-at-0x0D is [ASSUMED: GBATEK]].
- Detection rule: with `--trace-mask 14` (bus 2 + exception 4 + DMA 8), scan bus records with `address >= 0x0E000000` (SRAM/Flash probe, outcome `UNMAPPED`), and bus or DMA records with address in `0x0D000000-0x0DFFFFFF` where `access_class` is a data access or the record is a DMA record (EEPROM candidate). Report counts by region and the first address only; never print values (bus `value` fields contain fetched ROM words, i.e. game bytes, so raw traces stay private). Bus trace fields: `address`, `value`, `width`, `access_class`, `bus_outcome`, plus `instruction_address` of the current unit [VERIFIED: include/gamebloke/gamebloke.h:769-800; sample trace lines].
- Limit: trace capacity max 65,536 (`GBL_RUNNER_MAX_TRACE_RECORDS`); when exceeded the run is `HARNESS_FAIL` with reason `trace-output-full` and `trace.complete:false`, and the trace file is still written up to capacity [VERIFIED: runner/run.h:13, runner/run.c:1617-1622, 1680]. A bus trace emits roughly one to a few records per instruction (fetch plus data slots) [VERIFIED: src/cpu.c:3715-3725 record accounting]. The scope of the finding must therefore read "no backup-region access in the first N bus records / up to the first stop", never "the game does not use a save device".
- If attempt 3 overflows or the stop is a non-exception stop needing a PC, add one small stand-alone driver (new file, template `tests/witness/rkanoid_measure.c`, target in `tests/diagnostics.cmake`, which is not pinned). It would call `gbl_machine_init` + `gbl_load_rom`, then `gbl_cpu_run` in slices with a host-owned `gbl_trace_buffer`, draining the buffer after each slice (the buffer, count and `next_sequence` are host-owned; `gbl_cpu_run` returns `GBL_RUN_TRACE_OUTPUT_FULL` before executing a unit that does not fit, so draining and re-calling is the supported pattern), counting accesses per region, and on stop printing `machine->cpu.last_exception` (`current_address`, `next_address`, `thumb_state`, `kind`) and `stop_reason`. It is read-only against the public machine struct. [VERIFIED: include/gamebloke/gamebloke.h:1080-1091, 813-838; runner/run.c:1540-1560 runs `unit_limit = 1` per call]. This fits CONTEXT's "additive read-only reporting hook in the driver" and touches no `src/` behavior. Do not add it speculatively; make it a conditional plan gated on attempt-3 evidence.
- Optional static signal (no new code): a `grep -a -c` over the bind-mounted ROM inside the container for the library-version marker families (`SRAM_V`, `FLASH_V`, `FLASH512_V`, `FLASH1M_V`, `EEPROM_V`) records which families match, as booleans only. This is a read of the authorized file, adds a declared-device hint independent of how far the run gets, and prints no bytes. [ASSUMED: these marker strings are the common SDK library tags; not verified this session]. Label it "static string match", not "save type".

### Pattern 4: Host-enforced save denial via Docker

Facts about the host: `docker version` succeeded (client and server 29.5.2, `linux/arm64`, context `desktop-linux`, Docker Desktop VM). Local images include `ubuntu:24.04` but not the pinned 26.04 digest. No container was started with any owner content. [VERIFIED: commands this session]

Docker semantics (from the official docs fetched this session): `--mount` "does not automatically create a directory if the specified mount path does not exist on the host. Instead, it produces an error", unlike `-v`; read-only is `readonly` in `--mount`; `--read-only` "mounts the container's root filesystem as read only"; `--ipc none` gives "Own private IPC namespace, with /dev/shm not mounted"; `--security-opt no-new-privileges` disables gaining privileges. [CITED: docs.docker.com/engine/storage/bind-mounts, docs.docker.com/reference/cli/docker/container/run]

Recommended invariant argv (built by one function, used for decoy controls and real attempts; only `src=` and `--name` differ):

```
docker create --name gamebloke-golden-sun-<role>-<pid>-<epoch>
  --label gamebloke.project=gamebloke --label gamebloke.task=golden-sun-trace
  --read-only --network none --ipc none --cap-drop ALL
  --security-opt no-new-privileges --pids-limit 64 --cpus 2 --memory 1g
  --user 65534:65534
  --tmpfs /scratch:rw,noexec,nosuid,nodev,size=64m,mode=1777
  --mount type=bind,"src=<ROM or decoy>",dst=/rom/in.gba,readonly
  <image@sha256> sh -c '<wrapper>'
```

Design points the plan must carry:

1. Mount the single file, never its directory. A save file written beside the ROM then has no path inside the container, and the helper never lists the host directory (listing would inspect other extensions, forbidden). Use `--mount`, not `-v`, so a mistyped path fails instead of creating a directory on the host.
2. CSV quoting: the owner file name contains a comma and parentheses (`Golden Sun (USA, Europe).gba`). `--mount` values are comma-separated, so the `src=` field must be CSV-quoted (`"src=...,"` form with double quotes) and the decoy control must use a similarly shaped name (comma, space, parentheses) so a parse error is caught before the real ROM is involved. Quoting behavior is [ASSUMED: Docker CLI parses `--mount` with a CSV reader]; the decoy control verifies it empirically.
3. Create, inspect, then start. `docker create` runs nothing. `docker inspect` JSON must show `ReadonlyRootfs: true`, `NetworkMode: none`, exactly one bind mount with `RW: false` plus the one tmpfs, `CapDrop` includes ALL, and `Privileged: false`. Parse in memory; do not print `Mounts[].Source` (it is the private path).
4. Negative controls on a DECOY, never on the owner file. A control that tries to append to a mounted ROM would damage the owner's file if denial were broken. Run the controls in a container created from the same argv with a synthetic decoy at the same destination. Attempts (each must fail with a read-only/permission/network error): `: >> /rom/in.gba` (mount), `: > /rom/in.sav` and `: > /rom/in.srm` (sibling names under the read-only rootfs), `: > /usr/local/bin/x` and `: > /etc/x` (rootfs), `: > /tmp/x` (tmpfs not mounted there), a TCP connect via bash `/dev/tcp` (network), and a check that `/dev/shm` is not mounted (`--ipc none`). Positive controls: the decoy is readable (`head -c` byte count only), `/scratch` is writable (needed for the trace), the synthetic ARM and Thumb SWI ROMs baked into the image run to `no-bios-swi` with the expected opcode decode. A control that passes when it should fail marks the whole run `blocked`.
5. Read permission pitfall: with `--user 65534` and `--cap-drop ALL`, a ROM file that is mode 0600 and owned by another uid may be unreadable in the container. The helper may `stat` the single ROM path (metadata only) and give the decoy the same mode; an unreadable ROM is a distinct blocked reason (`rom-unreadable-in-container`), not a guest result. If it occurs, the least-risk remedy is running as the same numeric uid the VM presents, decided at plan time, not by widening the mount.
6. Writable surfaces that remain: the 64 MiB `/scratch` tmpfs (memory-backed, discarded at removal, no host path). `/dev/shm` is removed by `--ipc none`; `/dev/pts` and `/proc`/`/sys` are not writable data stores. No host-persistent writable location exists in the container.
7. Cleanup: `docker rm -f` only the container ids the helper created; `docker rmi` only the task image it built, unless the owner wants to keep it (record as kept); never `prune`. Name guard: refuse to remove anything not matching `gamebloke-golden-sun-`.
8. After the run, host-side `stat` of the single ROM path (size and mtime unchanged) is a cheap integrity check that needs no content read. Do not check for sibling save files (that would inspect other extensions).

Does this satisfy AGENTS.md "prove the selected host prevents save access before launching"? Technically yes for the container as the selected execution host: the read-only rootfs, read-only single-file bind and absence of any save path are kernel-enforced in the Docker VM and proven before the real ROM is mounted (decoy controls plus inspect of the actual container). The runner also structurally never opens a save path (its only `fopen` of inputs is the ROM and input script; outputs are explicit paths) [VERIFIED: runner/run.c:440; runner/main.c:518; runner/result.c:532,621,915-1051]. Residual owner judgment, to be flagged rather than decided: (a) whether a Docker Desktop Linux VM counts as the "selected host" (the owner's wording predates the container choice, but CONTEXT locked Docker); (b) whether the in-memory `/scratch` tmpfs is acceptable against "no writable mounts" (the alternative needs the additive stdout driver). The proof is of configuration plus decoy behavior; there is no way to prove the negative for the specific owner file without writing to it, so the helper must not try.

### Pattern 5: Build for Linux without game bytes

`scripts/linux-lane.sh` installs packages in the pinned image, copies a Git snapshot, and runs `cmake --preset ci` and `cmake --build --preset ci --target ... gamebloke-run ...` (the `runner-audio` preset builds `gamebloke-run` this way) [VERIFIED: scripts/linux-lane.sh:104-130]. It explicitly never mounts the checkout because it "may contain ignored owner content". Reuse that principle: the build context is a clean-tree, full-history snapshot made with `git clone --no-hardlinks` of the local repository into a task temporary directory (the technique scripts/linux-lane.sh uses at line 71), passed to `docker build -f CTX/scripts/golden-sun/Dockerfile CTX`, so only committed objects enter the context and the image cannot contain `private/`. A `git archive HEAD` context does NOT work: it has no `.git`, and `cmake --preset ci` fails in `gbl_ci_preflight` (CMakeLists.txt:8, cmake/CiPreflight.cmake:152 `git-history-unavailable`; full history and producer ancestry are required). A host probe of this shape (clone, then `cmake --preset ci`) configured in about 2.4 s on this host. Stage 1: pinned base, apt `gcc cmake ninja-build make python3 git ca-certificates libc6-dev`, `cmake --preset ci`, `cmake --build --preset ci --target gamebloke-run`, generate two synthetic control ROMs (ARM and Thumb SWI, a few hundred bytes of our own bytes) with a short Python line. Stage 2: the same pinned base, `COPY --from=build` the `gamebloke-run` binary and control ROMs, `mkdir /rom /scratch`. (The earlier claim that the build works without `.git` through an `nogit` revision fallback was wrong: that fallback covers only the libretro revision string, while the preflight needs history [VERIFIED: probe of the clone shape; CiPreflight.cmake:152].) Build identity to record: HEAD commit (require a clean tree so the clone equals the working tree), base image digest, task image id, binary sha256, `gcc`/`cmake` versions, `uname -m` of the container (arm64 via the host VM), and `gamebloke-run --version`. The Linux build differs from the macOS builds used in earlier phases, so cross-check: run the synthetic SWI ROMs on both the macOS `build/ci/gamebloke-run` and the container binary and require identical `reason`, `time.cycles`, `time.instructions` and trace records; this is the portability control for citing the Linux result. [VERIFIED: build/ci/gamebloke-run exists locally]

Pull of the pinned base needs network at build time; this is normal and carries no game content. Build runs in a container with network; runs use `--network none`.

### Pattern 6: Record, validator and CI registration (reuse Phase 43)

Reuse from `tests/gates/phase43_profile.py` and `test_phase43_profile.py` (read this session):

- Tracked record = front-matter header of exact `key: value` lines, then fixed `##` sections with pipe tables; a validator recomputes derived fields from counts and refuses mismatches; a unit test validates the REAL tracked file and a battery of mutated copies. Phase 43 names: `check_hygiene`, `front_matter`, `parse_header`, `parse_table`, `FORBIDDEN_CLAIM_WORDS = re.compile(r"real-time|playab|audible|frontend|hardware|hosted|speed-up|faster|slower", re.I)`, forbidden words checked on every line except the single pinned `claim:` line and table lines [VERIFIED: phase43_profile.py:899-901, 1186-1192].
- Private-dependent vs private-free command split: `run`/`build` need Docker and the private ROM and refuse in a fresh clone (`private-evidence-missing`); `validate-record` and `validate-options` are hermetic and are what CI runs [VERIFIED: phase43_profile.py:61-63].
- Suggested 44-TRACE.md header keys (names follow the house style, planner may adjust): `schema: gamebloke.phase44-trace/1`, `outcome: executed|blocked`, `blocked_reason` (or `none`), `build_commit`, `base_image_digest`, `binary_sha256`, `profile` (`agb direct-start bios-none rom-only`, profile_version 16), `rom_sha256` (digest only; CONTEXT allows digests), `save_denial_controls` (list of control ids all `denied`/`ok`), `loader_admission`, `stop_reason`, `termination`, `cycles`, `instructions`, `first_stop_kind` (`swi`|`none`|other), `swi_isa` (`arm`|`thumb`), `swi_opcode`, `swi_comment`, `stop_pc`, `frame_state`, `frame_reason`, `presentation: not-observed (headless, no frontend)`, `owner_observation` (cites the black screen as owner-reported, not measured), `backup_region_access` (`none-observed|observed|indeterminate`), `backup_scope` (records scanned and whether complete), `attempts` (3, with per-attempt stdout/trace sha256 pairs), `claim` (one pinned line). The validator recomputes `swi_comment` and `swi_isa` from `swi_opcode`, requires cross-attempt equality of `stop_reason`/`cycles`/`instructions`, requires `blocked` records to carry no observation values (every observation `not-run`), and requires `executed` records to list every control id.
- Do not put in tracked files: absolute or home paths (hygiene refuses `/Users/<name>` and `-Users-<name>-` shapes and emails) [VERIFIED: scripts/hygiene.sh:27-31], raw JSON/trace lines (they contain fetched ROM words), container ids, or any quote of ROM bytes. Digests, numbers and symbol names are allowed. A ROM SHA-256 in a public repo identifies the file but is not content; CONTEXT permits it; `docs/retail-triage.md` keeps digests private for its own scope, so mention the choice in the options note as an owner-visible decision (low risk).
- 44-G4-OPTIONS.md: header `schema: gamebloke.phase44-options/1`, `outcome_class` echoing the trace, `decision: owner-pending` and `status: blocking-human`, an options table (id, option, what it needs, what it does not claim, gate). Validator refuses language that decides (`we will`, `recommend adopting` style words; planner to define) and any BIOS/HLE implementation claim, and requires the line "No BIOS, HLE or save code was added" to be paired with a recomputable check that `git diff` of `src/` and BIOS paths is empty (see Validation Architecture).

CI registration traps (all verified this session):

| Trap | Evidence | What to do |
|---|---|---|
| New inventory row sorts between phase43 and `gates.python.*` | `tests/inventory/ci.txt` lines show `gates.phase43.profile.unit gate,unit` followed by `gates.python.nc.broken_arm control,gate` (byte-sorted file; every check re-asserts sortedness) | Add `gates.phase44.trace.unit gate,unit` immediately after the phase43 row |
| Phase 43's test pins its row neighbor | `test_phase43_profile.py:2274` `ROW_AFTER = "gates.python.nc.broken_arm control,gate"` and `check_inventory` requires `rows[index+1] == ROW_AFTER` | The same commit must edit that constant to `"gates.phase44.trace.unit gate,unit"`. Phase 41's `ROW_AFTER` stays (it points at the phase43 row) [VERIFIED: test_phase41_measure.py:1471] |
| Phase 43's `test_phase41_coupling_from_this_side` asserts token counts in `tests/ci_gates.cmake` | `len(re.findall("phase"+"43", text)) == 3` and `"phase41"` count 3; no other `*.cmake` file may contain either token [VERIFIED: test_phase43_profile.py:2370-2385]; current counts are 3 and 3 | The new block must not contain the substrings `phase41` or `phase43` (use "Phase 44 ..." with a space in the comment and no references to earlier phases). Add a mirror `test_phase43_coupling_from_this_side` in the new test requiring exactly 3 `phase44` tokens (NAME, module argument, `set_tests_properties`) and none in other `.cmake` files |
| Registration shape is pattern-checked | `check_registration` regexes: `gbl_add_test(NAME gates.phaseNN.x.unit ... LABELS gate unit ... -B -m unittest -v test_phaseNN_x ... WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates"` and exactly `set_tests_properties(<name> PROPERTIES TIMEOUT 60)`; exactly two name tokens [VERIFIED: test_phase43_profile.py:2296-2313; tests/ci_gates.cmake:189-194] | Copy the block verbatim, rename |
| Pinned-file gate | `OWNER_FILES` includes `tests/inventory/ci.txt` and `AGENTS.md` but both are in `LIVE_UNCHECKED`, so a new CTest row is allowed and drift is only recorded; `CMakeLists.txt` is pinned and not unchecked [VERIFIED per 43-RESEARCH Pattern 6 citing tests/gates/phase37_arm.py:41-64] | Do not edit `CMakeLists.txt`; any new driver target goes in `tests/diagnostics.cmake`; do not edit files during `verify-phase37-fast.sh` (owner-worktree-changed lesson) |
| Hygiene on tracked docs | `scripts/hygiene.sh --tree` | Run after writing records and this research file |

### Pattern 7: Outcome-class taxonomy for 44-G4-OPTIONS.md (options, not decisions)

AGENTS.md constraints on every option: BIOS bytes never in Git/CI; authored BIOS-stub or HLE code stays behind the separate G4 gate; the 2026-11-30 `gba_bios.bin` permission is file-identity/runtime-input only and implies no BIOS support or profile change; the `agb` profile today only accepts provider forms `none`, `project-stub`, `hle:<names>`, `replacement:<name>@<40-hex commit>`, `user-official@<64-hex sha256>`, with `hle:` names not checked against a table of BIOS calls [VERIFIED: docs/profile-agb.md:39-50, AGENTS.md]. Options by what the evidence names:

| Evidence outcome | Options opened (each remains owner/G4 authority) |
|---|---|
| `no-bios-swi` with number N, no backup access before it | (a) BIOS-less HLE of the named service subset, replay the same route, advance to the next first stop (authored stub code, G4-gated); (b) owner-supplied BIOS runtime profile (`user-official@sha256`; needs profile and BIOS-support work the 2026-11-30 permission does not authorize); (c) defer BIOS and take the BIOS-free hardware floor (timer/DMA/IRQ suites, rights review each) per the roadmap's near-term row; (d) stop with the evidence recorded |
| `no-bios-irq` | Same as above but the missing piece is the BIOS IRQ entry/dispatch path, a different stub surface than a SWI service |
| SWI stop preceded by a backup-region access | Backup media first (SRAM/Flash/EEPROM device model plus a save-file persistence policy kept outside the deterministic core), then re-trace; a decision on save persistence also needs the owner's save-file stance |
| Non-BIOS stop (`unsupported-instruction`, `undefined-instruction`, `bus-error`, `later-architecture-instruction`, data/prefetch abort) | CPU/bus gap, not BIOS: non-G4 core work becomes the next candidate; G4 not opened |
| `timeout` (`cycle-budget`) with no stop | The guest is running; options: extend the bound under the retail doc's "useful continuing progress" rule, investigate video (frame `reason`), later RetroArch presentation (deferred) |
| Loader refusal / open failure | Not a guest finding; fix input or harness |
| `blocked` (save denial unproven) | Owner approves an alternative sandbox, accepts the tmpfs scratch, or keeps TRACE-01 blocked |

Every row must say what it does not establish (no compatibility, accuracy or playability claim) and the note must end with the pending `blocking-human` decision. Keep the recommendation out of the validator-checked header; the note lists options only (CONTEXT: "this phase prepares the options and does not decide").

### Anti-Patterns to Avoid
- Running negative controls against the owner's ROM mount (could damage it if denial were broken); use a decoy.
- `-v` for the ROM (auto-creates host directories on a bad path) or mounting the `gameplay-test` directory (exposes siblings).
- Printing `docker inspect` output, `Mounts[].Source`, or the command line (carries the private path). Log control ids and booleans only.
- Treating `phase10.frame.state` as "presentation" or as "black screen" evidence.
- Claiming "no save device used" from absence within a truncated trace or after an early stop.
- Naming the BIOS service from the SWI number, or reading `last_exception` as a PC.
- Re-using `verify-retail-triage-local.py` (role-locked, requires the Phase 24 manifest and bindings).
- Editing `runner/` JSON output or `src/` for reporting: the runner's JSON is covered by schema/case tests (`tests/gates/runner_case.cmake`, `result_case.cmake`) and Phase 37 pins; new fields would ripple. Prefer a separate driver.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---|---|---|---|
| Running the guest and serializing stop/admission/frame | A new emulator loop for the base case | `gamebloke-run` | Already reports all three, tested across ARM/Thumb stops |
| Strict JSON, bounded private reads, process-group watchdog, atomic private writes | New helpers | `phase35_benchmark.py` helpers imported as Phase 43 does | Fail-closed behaviors already tested |
| Linux build environment | A bespoke toolchain script | Pinned Ubuntu base + the `ci` preset exactly as `linux-lane.sh` | Same digest, same preset, already proven in CI/lane |
| Hygiene scanning | Custom path regexes | `scripts/hygiene.sh --tree` plus the validator's `check_hygiene` | Tracked-file rules already centralized |
| Decoding exception kinds | New enum tables | Values from `include/gamebloke/gamebloke.h` (quoted above) | Source of truth |
| Save-device emulation to "see what it does" | Any SRAM/Flash model | Nothing; this phase observes only | Backup media is deferred and G4-adjacent |

**Key insight:** this phase is a measurement with a safety envelope. All the engineering risk sits in the envelope (container flags, controls, record hygiene), not in emulation.

## Runtime State Inventory

Not a rename/refactor/migration phase. Omitted. (Resources created at run time: one task image `gamebloke-golden-sun-runner:<sha12>`, per-attempt containers `gamebloke-golden-sun-*`, a build container, private evidence under `private/phase44-golden-sun/`. The helper must remove containers and decide image retention explicitly and record it.)

## Common Pitfalls

### Pitfall 1: Bus trace overflow hides the answer
**What goes wrong:** `--trace-mask 14 --trace-capacity 65536` returns `HARNESS_FAIL trace-output-full` if the stop is far into the run.
**Why:** Fetch, data and DMA records all count and the cap is fixed. [VERIFIED: runner/run.h:13, run.c:1617]
**How to avoid:** Use attempt 1 (no trace) to learn `time.instructions` first; if it exceeds roughly 20,000 instructions, expect overflow and go straight to the conditional driver.
**Warning signs:** `trace.complete: false`, termination `trace-output-full`.

### Pitfall 2: Comma in the ROM file name breaks `--mount`
**What goes wrong:** `--mount type=bind,src=...(USA, Europe).gba,...` is parsed as extra fields and Docker errors or misparses.
**How to avoid:** CSV-quote the `src=` field; prove with a decoy named with a comma and parentheses; build argv as a list (never a shell string).
**Warning signs:** Docker "invalid field" error at create time (safe: nothing runs).

### Pitfall 3: Trace file needs a writable path
**What goes wrong:** With `--read-only` and no tmpfs, `--trace-output` cannot be created (runner opens with exclusive create, so `/dev/stdout` fails). [VERIFIED: runner/result.c:532,621 use `"wbx"`]
**How to avoid:** tmpfs `/scratch` (owner-visible deviation) and dump the trace to stdout from a wrapper shell; or the stdout-only driver. Also the base image must contain `sh` and `cat` (Ubuntu does).

### Pitfall 4: Controls that touch real content
Covered in Anti-Patterns; add a unit test asserting the control argv never contains the real ROM source (the helper receives the real path only after controls pass).

### Pitfall 5: Mixing Linux and macOS results
A Linux arm64 binary has a different build identity from the macOS builds in earlier receipts. Record the identity and run the synthetic-ROM parity control before citing the result.

### Pitfall 6: Docker unreachable or slow pull
`docker version` works now, but the daemon may be stopped later and the 26.04 pull needs network. Both are `blocked(reason)` outcomes that must still produce a validated tracked record.

### Pitfall 7: Printing or committing identifying material
Raw JSON includes `rom_sha256`; traces include fetched ROM words. Keep both in `private/`; tracked note carries only the header fields. Never paste the stop PC neighborhood opcodes.

### Pitfall 8: Pinned-gate and sequencing traps
Do not edit tracked files while `verify-phase37-fast.sh` runs; commit the build inputs before building so the image identity equals HEAD; the phase 43 `ROW_AFTER` edit must land in the same commit as the new inventory row or `gates.phase43.profile.unit` fails.

### Pitfall 9: Overreading `claim.cart.kind: rom-only`
It states the profile, not what the cartridge has. Report it as profile identity only.

### Pitfall 10: ROM read permission inside the container
See Pattern 4 point 5; classify as blocked, do not loosen flags silently.

## Code Examples

### Decode the first SWI from an exception trace line
```python
# Source: opcode forms verified in tests/runner_test.c:247-248 and runner/run.c:561-565;
# GBL_EXCEPTION_SWI == 3 in include/gamebloke/gamebloke.h:639-649
def decode_swi(record):
    if record["category"] != 4 or record["exception_kind"] != 3:
        return None
    op = int(record["opcode"], 16)
    if op <= 0xFFFF:
        return {"isa": "thumb", "comment": op & 0xFF, "opcode": f"0x{op:08x}"}
    return {"isa": "arm", "comment": op & 0x00FFFFFF, "opcode": f"0x{op:08x}"}
```

### Scan a bus/DMA trace for backup-region probes (counts only)
```python
# Fields per include/gamebloke/gamebloke.h:769-800 and sample trace lines; UNMAPPED == 6
def scan_backup(lines):
    sram = eeprom = 0
    for r in lines:
        if r["category"] == 2:
            a = int(r["address"], 16)
            if a >= 0x0E000000:
                sram += 1
            elif 0x0D000000 <= a <= 0x0DFFFFFF and r["access_class"] != 0:  # confirm class meaning at plan time
                eeprom += 1
        elif r["category"] == 8:
            for k in ("source_address", "destination_address"):
                a = int(r["dma"][k], 16) if "dma" in r else 0
                if a >= 0x0E000000: sram += 1
                elif 0x0D000000 <= a <= 0x0DFFFFFF: eeprom += 1
    return sram, eeprom
```
(Note: `access_class` value meanings (0 = first fetch in the sample, 1 = sequential) must be read from `gbl_bus_access_class` in the header at plan time before relying on the EEPROM filter; the snippet is shape only.)

### Container argv builder (shape)
```python
def container_argv(name, image, src, wrapper):
    return ["docker", "create", "--name", name,
            "--label", "gamebloke.project=gamebloke", "--label", "gamebloke.task=golden-sun-trace",
            "--read-only", "--network", "none", "--ipc", "none", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--pids-limit", "64",
            "--user", "65534:65534",
            "--tmpfs", "/scratch:rw,noexec,nosuid,nodev,size=64m,mode=1777",
            "--mount", f'type=bind,"src={src}",dst=/rom/in.gba,readonly',
            image, "sh", "-c", wrapper]
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|---|---|---|---|
| macOS `sandbox-exec` default-deny probe (v9, Drill Dozer) | Container with read-only rootfs and read-only single-file mount | Phase 44 decision | The v9 probe returned `Operation not permitted` (`sandbox-apply-denied`), so host save denial was never proven [VERIFIED: 28-02-SUMMARY.md lines 95-104] |
| Retail helper bound to Phase 24 roles/manifests | New purpose-built helper, retail doc procedure kept as policy | Phase 44 | Retail helper cannot admit Golden Sun |
| `last_exception` kind only in JSON | Exception trace carries address and opcode | existing | SWI number needs the trace, not the JSON |

**Deprecated/outdated:** the Phase 24 retail binding procedure for this title; `--capture-swi-context` (Thumb 0x0B only).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `--mount` accepts a CSV-quoted `"src=..."` field so a comma in the file name is safe | Pattern 4 | Create fails (safe, nothing runs); fallback is a stdlib-free alternative such as a symlink-free copy into a scratch directory, which needs an owner nod |
| A2 | EEPROM is addressed in the `0x0D000000` window for images up to 16 MiB; SRAM/Flash in `0x0E000000+` (GBATEK) | Pattern 3 | Backup scan misses a probe; mitigated by also reporting any data access above the ROM end |
| A3 | ARM SWI conventional service index is `comment >> 16`, Thumb is the 8-bit immediate | Pattern 2 | Wrong label in the record; mitigated by recording the raw comment and not naming services |
| A4 | SDK library marker strings (`SRAM_V`, `FLASH_V`, `FLASH1M_V`, `EEPROM_V`) identify backup type | Pattern 3 | Optional static hint is misleading; labeled as a string match only |
| A5 | The first SWI stop occurs early enough that a 65,536-record bus trace covers it | Pattern 3, Pitfall 1 | Needs the conditional driver; attempt 1 reveals this cheaply |
| A6 | A 0600 owner-only ROM may be unreadable by uid 65534 inside the container | Pattern 4 | Blocked-reason path; uid choice decided at plan time |
| A7 | Docker Desktop applies the read-only bind and rootfs inside its Linux VM kernel | Pattern 4 | Weakens "host-enforced" argument; verified by the decoy controls, not by documentation |

## Open Questions

1. **Does an in-memory `/scratch` tmpfs satisfy "no writable mounts"?** (RESOLVED: owner decision [O] 2026-12-06 in 44-CONTEXT accepts the 64 MiB memory-only tmpfs; the stdout-only driver alternative is not needed)
   - Known: the runner needs a writable path to create a trace file; the tmpfs is memory-backed and discarded at removal; no host path is writable.
   - Unclear: the owner's intent for "no writable mounts".
   - Recommendation: proceed with tmpfs and list it in the owner-visible residuals; the stdout-only driver is the alternative if the owner objects. This is not a blocker for planning.
2. **Does a Docker container count as the "selected host" for the 2026-12-02 clarification?** (RESOLVED: owner decision [O] 2026-12-06 in 44-CONTEXT: the decoy-proven container counts as host-enforced save denial for this run; blocked if Docker is unavailable or any control fails)
   - Known: CONTEXT locked Docker; decoy controls plus inspect-before-start establish kernel-enforced denial before the ROM is mounted.
   - Unclear: owner's reading of "host".
   - Recommendation: state it plainly in 44-G4-OPTIONS.md under the `blocked` row and the executed-record limitations; the phase proceeds under the locked decision. Flag as a residual owner judgment.
3. **How far into the run is the first stop?** (RESOLVED: answered by evidence at execution; plan 44-10 gates the conditional driver on the needs_driver rule applied to attempts 1 to 3, defined in plan 44-01)
   - Unknown until attempt 1; drives whether the conditional driver is needed. Plan the driver as a gated task, not a base task.
4. **Frame validity semantics.** (RESOLVED: 44-CONTEXT research amendment: reported only as the Gamebloke capture contract phase10.frame, never as presentation or black screen) If attempt 1 times out instead of stopping, `phase10.frame` may be `invalid` for mode reasons; the record must say the capture contract is limited and not conflate it with presentation.
5. **Keep or delete the task image afterward?** (RESOLVED: 44-CONTEXT [O]: task image and containers are deleted afterwards and the deletion is recorded; the shared pinned base image is kept) Recommend delete the task image and containers, keep nothing, and record it; keep the pinned base image (shared, pre-existing semantics).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|---|---|---|---|---|
| Docker Engine (Desktop VM) | Build, controls, runs | yes | 29.5.2, linux/arm64, context `desktop-linux` | none; `blocked(docker-unavailable)` |
| `ubuntu:26.04@sha256:6a06...` image | Build and run base | no (only `ubuntu:24.04` listed) | n/a | `docker pull` (network at build time); if pull fails, `blocked(base-image-unavailable)` |
| macOS `build/ci/gamebloke-run` | Parity control | yes (built Dec 6) | 0.0.0 | rebuild with `cmake --preset ci` |
| Host Python 3 (stdlib) | Helper and tests | yes | n/a | none |
| Private ROM at exact owner path | Run | not checked (no read allowed); `stat` of the single known path is allowed at execution | n/a | `blocked(rom-missing)` |

**Missing dependencies with no fallback:** none for planning.
**Missing dependencies with fallback:** pinned Ubuntu image (pull).

## Validation Architecture

(`workflow.nyquist_validation` is true in `.planning/config.json`.)

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Python `unittest` (stdlib), driven by CTest as `gates.phase44.trace.unit` |
| Config file | none; registration in `tests/ci_gates.cmake`, row in `tests/inventory/ci.txt` |
| Quick run command | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace` |
| Full suite command | `ctest --test-dir build/ci -R "gates[.]phase(37\|41\|43\|44)" --output-on-failure`, then `sh scripts/hygiene.sh --tree`, then the configured `sh scripts/verify-phase37-fast.sh` on a clean tree |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TRACE-01 | Real tracked 44-TRACE.md validates; four observations present and separate; `presentation: not-observed` | unit (hermetic) | `python3 -B -m unittest -v test_phase44_trace.RecordTests` | Wave 0 |
| TRACE-01 | Blocked record has no observation values; each blocked reason code accepted; executed record lacks a control id, refused | unit + mutation | `... RecordMutationTests` | Wave 0 |
| TRACE-01 | Container argv: all invariant flags present, `--mount` not `-v`, `readonly`, CSV-quoted src, no real-ROM source in control argv, names start `gamebloke-golden-sun-` | unit with stub docker | `... ContainerArgvTests` | Wave 0 |
| TRACE-01 | Control failure (a write succeeds) or inspect mismatch yields `blocked` and the real ROM is never mounted | unit with stub docker | `... ControlGateTests` | Wave 0 |
| TRACE-01 | Cleanup removes only task-named resources; broad prune never invoked | unit with stub docker | `... CleanupTests` | Wave 0 |
| TRACE-02 | SWI decode ARM and Thumb from real-runner sample lines (constants captured from synthetic ROMs); validator recomputes comment/ISA from opcode and refuses mismatch | unit | `... DecodeTests` | Wave 0 |
| TRACE-02 | Backup-scan on synthetic bus/DMA lines (unmapped `0x0E...`, ROM-window `0x0D...`, none) and overflow marks `indeterminate` | unit | `... BackupScanTests` | Wave 0 |
| TRACE-02 | Attempt cross-check: differing cycles/instructions/reason across attempts refused | unit | `... AttemptConsistencyTests` | Wave 0 |
| TRACE-03 | 44-G4-OPTIONS.md validates, status `blocking-human`, no decision language, no BIOS/HLE implementation claim | unit | `... OptionsTests` | Wave 0 |
| TRACE-03 | No BIOS/HLE/SWI behavior change: `git diff` of `src/`, `runner/`, `adapters/` between the phase base and HEAD is empty (or limited to the conditional driver's new files) | local check in phase gate | `git diff --stat <base>..HEAD -- src runner adapters` | gate step |
| all | Hygiene: no home paths, emails, credentials in tracked records | tool | `sh scripts/hygiene.sh --tree` | exists |
| all | Registration: row position, 3 `phase44` tokens, TIMEOUT 60, phase43 `ROW_AFTER` updated | unit | `... RegistrationTests`; `python3 -B -m unittest -v test_phase43_profile` | Wave 0 / edit |
| all | Local-only live run: controls pass, three attempts, Linux/macOS parity on synthetic SWI ROMs | local, not CI | `python3 -B tests/gates/phase44_trace.py run` (private-dependent) | Wave N |

### Sampling Rate
- **Per task commit:** the quick run command; `sh scripts/hygiene.sh --tree` after any tracked record or doc.
- **Per wave merge:** `ctest` filter above plus `python3 -B -m unittest -v test_phase43_profile test_phase41_measure` to catch the coupling traps.
- **Phase gate:** full suite green on a clean tree, then the local `run` (executed or recorded `blocked`), then validator on the real tracked 44-TRACE.md and 44-G4-OPTIONS.md.

### Wave 0 Gaps
- [ ] `tests/gates/phase44_trace.py` and `test_phase44_trace.py` (including `check_inventory` / `check_registration` mirrors)
- [ ] `tests/gates/phase44_docker_stub.sh` offline docker witness
- [ ] `scripts/golden-sun/Dockerfile`
- [ ] Edit `test_phase43_profile.py` `ROW_AFTER`; add inventory row and cmake block
- [ ] Negative controls required by AGENTS ("meaningful negative control"): mutated tracked record fails; a stub-docker scenario where a mount write unexpectedly succeeds yields `blocked`

## Security Domain

`security_enforcement` is enabled (absent flag treated as enabled; `security_asvs_level: 1`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|------------------|
| V2 Authentication | no | n/a (local only) |
| V3 Session Management | no | n/a |
| V4 Access Control | yes | Container confinement: single read-only file mount, read-only rootfs, no network, dropped capabilities, non-root user |
| V5 Input Validation | yes | Strict JSON parsing of runner output (`strict_json_bytes`), size-capped reads, recompute-and-compare validator; ROM is untrusted input handled by the runner's own length checks |
| V6 Cryptography | no | SHA-256 for identity only (`hashlib`), nothing hand-rolled |
| V12 Files and Resources | yes | Exclusive-create outputs, private ignored storage, no tracked raw evidence, hygiene gate |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Save/ROM modification by a guest or tool | Tampering | Read-only bind, read-only rootfs, decoy-only controls, ROM stat check afterward |
| Host path or rights-bearing data leaking into tracked files | Information disclosure | `check_hygiene`, forbidden-claim and path rules, digests/numbers only, raw evidence under ignored `private/` |
| Argument injection via path with commas/quotes | Tampering | argv as a list, CSV-quoted mount field, decoy name containing a comma |
| Container escape or network exfiltration | Elevation / Info disclosure | `--network none`, `--cap-drop ALL`, `no-new-privileges`, non-root, pids/memory limits (the runner is trusted project code; the guest runs inside an emulator, not natively) |
| Resource collisions or collateral deletion in Docker | Tampering | task-named resources only, label filters, no prune |
| Malformed or truncated runner/trace output misread as success | Spoofing | schema check, `trace.complete` check, cross-attempt equality, `indeterminate` state |

## Sources

### Primary (HIGH confidence)
- Repo files read this session: `AGENTS.md`, `44-CONTEXT.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `docs/retail-triage.md`, `docs/bus-api.md`, `docs/profile-agb.md`, `runner/{main.c,run.c,run.h,result.c}`, `src/{bus.c,loader.c,cpu.c}` (cited ranges), `include/gamebloke/gamebloke.h`, `scripts/{linux-lane.sh,hygiene.sh}`, `tests/gates/{phase43_profile.py,test_phase43_profile.py,test_phase41_measure.py,linux_snapshot_docker.sh}`, `tests/ci_gates.cmake`, `tests/inventory/ci.txt`, `tests/diagnostics.cmake`, `CMakePresets.json`, v9 `28-02-SUMMARY.md`, `43-RESEARCH.md`, `43-DECISION.md`
- Local commands this session: `docker version`, `docker image ls`, `docker context show`, one run of `build/ci/gamebloke-run` on a generated 512-byte synthetic ROM (output quoted above), `cmake`-free file inspection
- Docker docs: bind mounts and `docker container run` reference (see CITED tags)

### Secondary (MEDIUM confidence)
- 43-RESEARCH.md statements about `phase37_arm.py` pinned/`LIVE_UNCHECKED` sets (re-confirmed indirectly through the Phase 43 test and inventory rows, not re-read from `phase37_arm.py`)

### Tertiary (LOW confidence)
- GBATEK conventions for EEPROM window, SWI comment/index convention, SDK marker strings (training knowledge; tagged `[ASSUMED]`)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, all components exist in the repo or on the host
- Architecture: HIGH for the runner path; MEDIUM for Docker flags (documented, un-exercised); the conditional driver is MEDIUM until attempt 1 shows the stop depth
- Pitfalls: HIGH for repo traps, MEDIUM for Docker Desktop file-permission behavior

**Research date:** 2026-12-06
**Valid until:** 2026-12-20 (Docker Desktop behavior and the pinned image state can change; repo mechanics change only with commits)
