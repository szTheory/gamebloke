# Phase 47: Profile/Runner/Consumer Integration - Research

**Researched:** 2026-12-09
**Domain:** C17 core/runner integration, CMake/CTest evidence gates, installed-consumer relocation
**Confidence:** HIGH (all repo facts read directly), MEDIUM (implementation choices are recommendations)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
#### Owned synthetic HLE-SWI ROM
- Add a generated `owned-hle-cpuset.gba` fixture (like `owned-arm-swi.gba`) that
  executes `hle:cpuset` copy and fill through the real runner under `agb-hle` and
  records its verdict in the IWRAM mailbox. Generated at test time; digest
  recorded; no checked-in binary required.
- The ROM exercises dispatch (Thumb and/or ARM) and the CpuSet memory effects;
  the test asserts `status`, `reason`, `claim.bios_provider == "hle:cpuset"`, the
  mailbox verdict, and the copied/filled memory. Controls: the same ROM under
  `agb` (no HLE) stops at `no-bios-swi`; an unsupported SWI under `agb-hle`
  stops `unsupported-hle-swi`.

#### Evidence manifest
- New `contracts/hle-evidence.json` (schema `gamebloke.hle-evidence/1`) lists the
  HLE check IDs public CI must run. A gate compares the manifest against the CI
  inventory so a dropped HLE check fails. Service semantics stay in
  `contracts/hle-services.json`; CI bookkeeping stays separate.
  — **Reversibility:** costly — a public contract read by the evidence/inventory
  gate and later close-out.

#### Installed-consumer / relocation
- Install `profiles/agb-hle.json` into the package under
  `share/gamebloke/profiles/` and extend the existing `runner.relocation` gate to
  run the relocated installed runner with `--profile <relocated>/share/...`.
  The gate proves the profile ships, the relocated runner reads it, and
  `claim.bios_provider` is still `hle:cpuset` with the semantic CpuSet effects.
  — **Reversibility:** costly — packaging contents are a published install
  contract.

#### Decided autonomously
- [ROM] Q: "How is the HLE-SWI ROM produced?" → Selected: "generated `owned-hle-cpuset.gba`, digest recorded" — test-only fixture.
- [Checks] Q: "What does the ROM assert?" → Selected: "dispatch + CpuSet memory effects + mailbox verdict, with no-HLE and unsupported controls" — test-only.
- [Lanes] Q: "Where do the new gates run?" → Selected: "ci + hygiene (hygiene for manifest/inventory comparison), exact inventory rows" — inventory edits.

### Claude's Discretion
- The ROM's instruction layout, mailbox case IDs, the gate names, and the exact
  JSON keys in `contracts/hle-evidence.json` beyond the required check-id list.

### Deferred Ideas (OUT OF SCOPE)
- Golden Sun route replay under `agb-hle` — Phase 48 (local/private).
- Evidence-ceiling docs, CI timeout recalibration, audit — Phase 49.
- Other BIOS services — v2 requirements.
- BIOS file execution, save access, real-time, presentation, license/release —
  out of scope owner gates.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-08 | An owned synthetic HLE-SWI ROM exercises dispatch and CpuSet through the runner, and an installed-consumer/relocation gate proves the profile and claim survive install; public CI uses only owned synthetic content. | Fixture producer/wiring (§Pattern 1), runner invocation and result fields (§Pattern 2), install/relocation extension (§Pattern 3), evidence-manifest/inventory gate (§Pattern 4), exact test IDs and lane inventories (§Validation Architecture). |

</phase_requirements>

## Summary

Phase 46 shipped the HLE engine and the profile→mask seam; Phase 47 proves both through the real runner and through an installed + relocated package. The work is entirely composition and evidence: a generated owned ROM, one install rule, one relocation extension, one new evidence manifest plus its gate, and exact lane inventory rows.

The single most important correction to the phase context: the owned fixture producer is **not** `tests/determinism_test.c:1634` or `tests/runner_test.c:5650`. Those lines are *consumers* that read a generated file via `gbl_interleave_fixture` / `gbl_test_runner_hle_dispatch`. The producer is `tests/fixtures/instruction_image.c` (`generate_all`, `make_exception_image`), executed at **build time** by the `gbl_instruction_image` target into `${CMAKE_BINARY_DIR}/generated/fixtures` (`CMakeLists.txt:409-451`). A new fixture means adding a name to `GBL_OWNED_FIXTURE_NAMES` and emitting the image in `generate_all`.

Second key fact: the runner emits a real `PASS` only when the ROM has fixture metadata. With `--rom` but no `--fixture`, a mailbox-PASS guest is classified `GUEST_STOP` / `unregistered-content` (`runner/run.c:1916-1930`), while `semantic.state == "pass"` is still emitted (`runner/result.c:1945-1952`). The in-process `gbl_runner_execute` result exposes `result.semantic.status == GBL_MAILBOX_PASS` directly. Therefore either (a) register a `synthetic-control-hle-cpuset` row in the generated control index to get `status == PASS`, or (b) assert the semantic PASS + `claim.bios_provider` without fixture metadata. This brief recommends (a) for the CI CLI gate and (b) for the relocation gate, which installs the production runner (no production manifest row is required).

**Primary recommendation:** Generate a single ARM `EF0B0000` HLE ROM that performs one 32-bit copy and one 32-bit fill, verifies the destination in-guest, and writes a five-word PASS mailbox; register it in the control index as `synthetic-control-hle-cpuset`; run it in-process and via a new `hle.runner.cpuset` CLI gate; extend `runner.relocation` with the installed `agb-hle` profile; and add a hermetic `gates.hle.evidence.unit` gate that pins `profiles/agb.json` and reconciles `contracts/hle-evidence.json` with `tests/inventory/ci.txt`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Generate owned HLE ROM bytes | Build (CMake custom command → native C generator) | — | Existing owned fixtures are build artifacts under `generated/fixtures`, not checked-in binaries (`CMakeLists.txt:409-451`). |
| Execute HLE SWI + CpuSet | Canonical core (`src/cpu.c`) | Runner (profile→mask) | The core owns SWI dispatch and CpuSet semantics (`src/cpu.c:2542-2654`); the runner only maps `bios_provider` to a mask (`runner/run.c:479-485`). |
| Report provider/claim + mailbox verdict | Runner result contract | Guest mailbox | `claim.bios_provider` comes from the profile (`runner/result.c:1853-1858`); the verdict is the IWRAM mailbox (`include/gamebloke/gamebloke.h:987-1012`). |
| Install profile asset | CMake install rules | Relocation gate | `install(TARGETS gamebloke-run ... bin)` is the only default runner asset today (`CMakeLists.txt:632`); the profile must be added beside it. |
| Prove install + relocation | `runner.relocation` CMake gate | Production runner CLI | The gate installs to a prefix, renames it, runs from an unrelated cwd (`tests/gates/runner_relocation.cmake:34-56`). |
| Reconcile HLE evidence with CI | New hermetic Python gate | `tests/inventory/ci.txt` | Inventory compares registration to a checked-in file at configure time (`cmake/GblTests.cmake:64-69`); a manifest gate must compare against that same file. |

## Standard Stack

No new third-party packages are introduced. The phase uses the existing stack.

### Core
| Tool / Library | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| C17 compiler (host `cc`) | repo floor C17 | Fixture image generator and tests | `tests/fixtures/instruction_image.c` is plain C17 compiled by `gbl_instruction_image` (`CMakeLists.txt:390-391`). |
| CMake | `3.25` floor | Build, install, gate scripts | Every gate script starts `cmake_minimum_required(VERSION 3.25)`; install/relocation uses `cmake --install`. |
| CTest | bundled with CMake | Lane registration/inventory | `gbl_add_test` registers and records exact inventory lines (`cmake/GblTests.cmake:19-61`). |
| Python 3 | `3.8` floor | Hermetic manifest/inventory gate | Same pattern as `tests/gates/test_hle_parity.py`; Python is already resolved for ci+hygiene (`tests/ci_gates.cmake:52-53`). |

### Supporting
| Tool | Purpose | When to Use |
|------|---------|-------------|
| `file(SHA256 ...)` | Record/compare fixture and profile digests | Control-index row digest and `agb` profile pin. |
| `string(JSON ...)` | Parse runner result JSON in CMake gates | CLI assertions in `tests/gates/*.cmake`. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Control-index row | Assert semantic PASS without `--fixture` | Simpler wiring, but the CLI result is `GUEST_STOP`/`unregistered-content`, not `PASS`; weaker status/reason evidence. |
| Python manifest gate | CMake `-P` script | CMake JSON parsing is awkward for inventory reconciliation; Python mirrors the existing `test_hle_parity.py` and is hermetic. |
| Separate profile component | Default install component | A component would avoid touching `libretro.package.layout`, but then relocation must install two components; the context says install into the package, so one default install is simpler. |

**Installation:** none.

**Version verification:** No package to verify. All tools are repo-pinned: `cmake_minimum_required(VERSION 3.25)` and `find_package(Python3 3.8 ...)`.

## Package Legitimacy Audit

No external packages are installed or added by this phase. The fixture generator, git JSON reader, and gate scripts are all in-repo C17/CMake/Python. No `npm`/`pip`/`cargo` additions.

## Architecture Patterns

### System Architecture Diagram

```
tests/fixtures/instruction_image.c  (C17 producer)
        │  generate_all()
        ▼
build/generated/fixtures/owned-hle-cpuset.gba
        │
        ├──► CMake GenerateFixtureIndex.cmake
        │        ├─ production index  (tests/fixtures/manifest.json rows)
        │        └─ control index     (+ synthetic-control-hle-cpuset row, digest recorded)
        │
        ├──► runner_test (compiled with control index)
        │        └─ gbl_runner_execute(rom, fixture_id=synthetic-control-hle-cpuset,
        │                              profile=profiles/agb-hle.json)
        │              └─ result: status PASS, claim.bios_provider=hle:cpuset,
        │                         semantic.state=pass, semantic.case_id=<id>
        │
        ├──► gamebloke-run-control CLI gate (hle.runner.cpuset)
        │        └─ same assertions through --rom/--fixture/--profile JSON output
        │
        └──► cmake --install BIN --prefix P
                 ├─ bin/gamebloke-run
                 └─ share/gamebloke/profiles/agb-hle.json
                        │  RENAME P → moved
                        ▼
                 moved/bin/gamebloke-run --rom owned-hle-cpuset.gba
                        --profile moved/share/gamebloke/profiles/agb-hle.json
                        └─ result: claim.bios_provider=hle:cpuset, semantic.state=pass
                                   (status GUEST_STOP/unregistered-content: no production row)

contracts/hle-evidence.json ──► gates.hle.evidence.unit (Python, hermetic)
        │                          ├─ every check id ∈ tests/inventory/ci.txt
        │                          └─ profiles/agb.json sha256 == pinned 16-lineage digest
        ▼
tests/inventory/{ci,hygiene}.txt
```

### Recommended Project Structure (files touched)
```
tests/fixtures/instruction_image.c     # add make_hle_cpuset_image + generate_all entry
CMakeLists.txt                         # fixture name, index arg, install rule, test compile def
cmake/GenerateFixtureIndex.cmake       # optional control row/digest
runner/run.c / runner/result.c         # no change expected; cited as contract
tests/runner_test.c                    # in-process HLE cpuset case (count 44→45)
tests/gates/hle_runner.cmake           # new CLI gate
tests/gates/test_hle_evidence.py       # new hermetic manifest/inventory gate
tests/gates/runner_relocation.cmake    # installed-profile scenario
tests/gates/libretro_package.cmake     # default-install layout expectation
tests/core.cmake                       # hle.runner.cpuset registration
tests/ci_gates.cmake                   # gates.hle.evidence.unit registration
tests/inventory/{ci,hygiene}.txt       # exact sorted rows
contracts/hle-evidence.json            # new public bookkeeping contract
profiles/agb-hle.json                  # installed, unchanged content
```

### Pattern 1: Owned fixture generation is a build step, not a test step

**What:** `gbl_instruction_image` compiles `tests/fixtures/instruction_image.c`; a custom command runs it into `${GBL_FIXTURE_DIR}` = `${CMAKE_BINARY_DIR}/generated/fixtures` (`CMakeLists.txt:323-326,390-391,442-451`). Names listed in `GBL_OWNED_FIXTURE_NAMES` are declared outputs (`CMakeLists.txt:409-441`), so the index command depends on them (`CMakeLists.txt:599-604`).

**When to use:** Adding any owned ROM.

**Example (verified producer fact):**
```c
// Source: tests/fixtures/instruction_image.c:640-641
make_exception_image(image, UINT32_C(0xEF000042)); /* SWI #0x42 */
okay = write_image(directory, "owned-arm-swi.gba", image) && okay;
```
The HLE ROM adds a sibling `make_hle_cpuset_image(image)` call and `owned-hle-cpuset.gba` to `GBL_OWNED_FIXTURE_NAMES`.

### Pattern 2: Runner invocation and the two result shapes

**What:** The runner reads only the top-level `bios_provider` from a bounded profile (`runner/run.c:2039-2065`) and maps exactly `hle:cpuset` to the mask (`runner/run.c:479-485`). It applies the mask after machine/ROM identity checks (`runner/run.c:2340-2346`). The CLI is `gamebloke-run --rom PATH [--fixture ID] [--profile PATH] --cycles N`; exit is `0` only for `PASS` (`runner/main.c:693-698,890`).

**When to use:** Any runner integration case.

**Two result shapes:**
- With `--fixture synthetic-control-hle-cpuset`: `status="PASS"`, `reason="guest-mailbox-pass"`, `semantic.state="pass"`, `claim.bios_provider="hle:cpuset"`.
- Without `--fixture`: `status="GUEST_STOP"`, `reason="unregistered-content"`, `semantic.state="pass"` (mailbox still read), `claim.bios_provider="hle:cpuset"` when the profile is passed.

**Verified strings:**
- `runner/run.c:1922-1929`: `"guest-mailbox-pass"`, `"guest-mailbox-fail"`, `"mailbox-complete"`.
- `runner/run.c:1918-1921`: `"unregistered-content"`.
- `runner/result.c:1853-1858`: claim key `"bios_provider"`; fallback `"none"`.
- `runner/result.c:1945-1951`: `"semantic":{"state":...,"case_id":"..."}`.

### Pattern 3: Install + relocation extension

**What:** `runner_relocation.cmake` installs the build tree to a prefix, renames the prefix, and runs both build-tree and installed runners from an unrelated cwd, comparing exit status, JSON bytes, and trace bytes (`tests/gates/runner_relocation.cmake:34-56,58-280`). The exact install layout is asserted at line 53.

**When to use:** Extending the existing `runner.relocation` test (same test id; no new inventory row).

**How to extend without breaking `_admitted` / `_control`:**
- Add `install(FILES .../profiles/agb-hle.json DESTINATION share/gamebloke/profiles)` beside `install(TARGETS gamebloke-run ... bin)` (`CMakeLists.txt:632`).
- Update the exact-layout assertion to `bin/gamebloke-run;share/gamebloke/profiles/agb-hle.json` (`tests/gates/runner_relocation.cmake:53`) **and** the default-install assertion in `tests/gates/libretro_package.cmake:115-117` (same default component).
- Add a separate helper (e.g. `gbl_check_relocation_hle`) invoked from the `clean`/`admitted` branch at lines 396-404. It must not run in the `missing-executable` branch, which returns `missing-executable` first (lines 58-64,417-419).
- Assert installed profile bytes equal the source profile, installed runner `--help` documents `--profile PATH`, and the HLE run's JSON has `claim.bios_provider=="hle:cpuset"` + `semantic.state=="pass"` + expected `case_id`.
- Keep a missing-profile negative control: pointing `--profile` at a non-existent path must produce `reason=="profile-missing"` (the runner's refusal path at `runner/run.c:2039-2057`).

### Pattern 4: Manifest ↔ CI-inventory gate

**What:** `gates.hle.parity.unit` is the model: a hermetic Python unittest registered in ci+hygiene with a `records` label so the hygiene preset selects it (`tests/ci_gates.cmake:47-60`). The hygiene preset filter is exactly `^(hygiene|signature|manifest|pins|records)$` (CMakePresets.json:125).

**When to use:** The new evidence-manifest gate.

**Recommended gate contract (`tests/gates/test_hle_evidence.py`, `gates.hle.evidence.unit`):**
1. Parse `contracts/hle-evidence.json`; require `schema == "gamebloke.hle-evidence/1"`, a non-empty unique `checks` list of `[A-Za-z0-9_.-]+` ids, and reject unknown top-level keys.
2. Parse `tests/inventory/ci.txt`; every `checks` id must be the first field of a row (dropped check fails).
3. Reverse direction over a closed rule: every CI inventory row whose id matches the HLE-check prefixes and is not a control/positive row must be listed. Suggested prefixes: `cpu.hle`, `hle.`, `gates.hle.`, `profile.lint.agb-hle`, `runner.relocation`; exclude the gate itself (`gates.hle.evidence.unit`) and rows with a `control` or `positive` label.
4. Pin `profiles/agb.json`: `sha256 == "13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d"` and `profile_version == 16`; assert `profiles/agb-hle.json` `contract_version == 16` and `bios_provider == "hle:cpuset"`.
5. Negative controls (in-memory copies, never tracked files): remove a listed check → fails; add an unknown check → fails; change the pinned digest → fails.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Owned fixture bytes | A checked-in binary or a shell/assembler pipeline | `tests/fixtures/instruction_image.c` + `GBL_OWNED_FIXTURE_NAMES` | Existing generators are deterministic, byte-recorded, and already wired to the index digest. |
| HLE dispatch/CpuSet | A runner-side stub or a second emulator path | `gbl_machine_set_hle_services` + `src/cpu.c` HLE path | Phase 46 already owns the semantics; the runner must only map the profile. |
| Profile→HLE mapping | A new substring parser | `gbl_runner_hle_mask_from_provider` | Exact-token comparison is already security-reviewed (`runner/run.c:473-485`). |
| Mailbox verdict format | A new result schema | Five-word IWRAM mailbox | `gbl_mailbox_read` and the guest convention already define PASS/FAIL (`include/gamebloke/gamebloke.h:987-1012`). |
| Inventory consistency | A new CI parser in CMake | Configure-time `gbl_inventory_compare` + Python gate reading the same file | Duplicating registration logic would drift. |

**Key insight:** In this repo, "evidence" is a set of tracked text contracts compared mechanically. The phase's value is connecting existing authorities (fixture index, profile, inventory) rather than adding a new execution mechanism.

## Common Pitfalls

### Pitfall 1: Assuming the fixture is generated at test time from `determinism_test.c`
**What goes wrong:** The plan edits the wrong file or tries to make `gbl_interleave_fixture` produce bytes.
**Why it happens:** The context cites consumer lines (`tests/determinism_test.c:1634`, `tests/runner_test.c:5650`).
**How to avoid:** Edit `tests/fixtures/instruction_image.c` and `CMakeLists.txt`. `gbl_interleave_fixture` only `fopen`s the generated file (`tests/determinism_test.c:845-862`).
**Warning signs:** The fixture directory is empty at runner_test time, or CMake has no `owned-hle-cpuset.gba` output.

### Pitfall 2: Expecting PASS without fixture metadata
**What goes wrong:** The CLI gate asserts `status=="PASS"` but gets `GUEST_STOP`/`unregistered-content`.
**Why it happens:** `gbl_runner_classify_terminal` branches on `metadata == NULL` first (`runner/run.c:1916-1930`).
**How to avoid:** Pass `--fixture synthetic-control-hle-cpuset` in the CI gate (control index) or assert `semantic.state=="pass"` only in the relocation gate (production runner).
**Warning signs:** Exit code 1 with a PASS mailbox.

### Pitfall 3: Breaking the exact default-install layout
**What goes wrong:** Adding the profile to the default component makes `libretro.package.layout` fail with `unexpected-default-install-layout`.
**Why it happens:** That gate asserts the default install is exactly `bin/gamebloke-run` (`tests/gates/libretro_package.cmake:115-117`).
**How to avoid:** Update both exact-layout assertions (`libretro_package.cmake:115-117` and `runner_relocation.cmake:53`) in the same change.
**Warning signs:** `runner-relocation: unexpected-install-assets` or `unexpected-default-install-layout`.

### Pitfall 4: Control-index wiring breaks hermetic sandbox generators
**What goes wrong:** `result_channel_metadata.cmake` invokes `GenerateFixtureIndex.cmake` directly with only `GBL_CONTROL_IMAGE`; an unconditional requirement for `GBL_CONTROL_HLE_CPUSET_IMAGE` fails it.
**Why it happens:** The generator is called from multiple contexts (`tests/gates/result_channel_metadata.cmake:500-515`).
**How to avoid:** Make the new control id conditional on `DEFINED GBL_CONTROL_HLE_CPUSET_IMAGE` (mirror the timer0 pattern at `cmake/GenerateFixtureIndex.cmake:205-208`) and add the image to `control_checks` only when defined.
**Warning signs:** Sandbox gate fails with `fixture-index: usage`.

### Pitfall 5: Overstating control-row rights/labels
**What goes wrong:** `runner_metadata` fails with `synthetic-control-authority-overstated`.
**Why it happens:** It requires the control manifest to contain `local-only` and `no redistribution grant`, and to not contain `public-ci` (`tests/gates/runner_metadata.cmake:144-150`).
**How to avoid:** Reuse the existing control license string and `permitted_use: ["local-only"]` (`cmake/GenerateFixtureIndex.cmake:211-213`). If using `project-authored`, keep an inline notice containing "no redistribution grant".
**Warning signs:** `runner-metadata: synthetic-control-authority-overstated`.

### Pitfall 6: Forgetting the runner test count
**What goes wrong:** `runner.unit` fails with a TAP count mismatch.
**Why it happens:** The default suite requires `gbl_test_number == GBL_RUNNER_TEST_COUNT` (`tests/runner_test.c:22-26,6270-6280`).
**How to avoid:** Bump `GBL_RUNNER_TEST_COUNT` from `44u` to `45u` when adding the in-process HLE case, and add the `gbl_test_case(...)` beside the existing HLE checks (`tests/runner_test.c:6238-6243`).
**Warning signs:** `runner_test: test setup failed` or a count assertion.

### Pitfall 7: Using the wrong ARM SWI encoding
**What goes wrong:** The ROM dispatches to unsupported service 0 instead of CpuSet.
**Why it happens:** ARM uses the upper 8 bits of the 24-bit comment; `EF00000B` is `SWI #0x0B`, not CpuSet.
**How to avoid:** Use `EF0B0000` for ARM CpuSet and `DF0B` for Thumb, exactly as contracted (`contracts/hle-services.json:7-10`). `EF00000B` is explicitly the unsupported-control encoding already used in `tests/runner_test.c:260`.
**Warning signs:** `unsupported-hle-swi` when expecting PASS.

### Pitfall 8: Fixture image/literal layout overflow
**What goes wrong:** The builder refuses (`arm_finish` returns false) or literals overlap Thumb code.
**Why it happens:** Images are `0x240` bytes; `arm_finish` places the literal pool immediately after the last ARM instruction and requires forward PC offsets (`tests/fixtures/instruction_image.c:148-205,7-17`).
**How to avoid:** Keep the HLE ROM ARM-only (recommended), or reserve the existing Thumb region (`THUMB_CODE_OFFSET = 0x1A0`) and verify the literal pool fits. Store source data at a fixed ROM offset below `0x240` and verify memory by re-loading the destination base (CpuSet advances r0/r1 on 32-bit transfers).
**Warning signs:** Missing fixture after build, or a guest stop at the first instruction.

### Pitfall 9: Hygiene lane cannot build
**What goes wrong:** The evidence gate is registered in hygiene but imports a compiled artifact or needs a build tree.
**Why it happens:** The hygiene lane builds nothing (`tests/ci_gates.cmake:9-11`).
**How to avoid:** Keep `test_hle_evidence.py` pure text/JSON reading of tracked files. Register only the runner/fixture gates in ci.
**Warning signs:** `cmake --workflow --preset hygiene` fails at configure or test.

## Code Examples

Verified encodings and contracts the implementation must use (not implementation code):

### SWI encodings and service number
```json
// Source: contracts/hle-services.json:5-10
"name": "cpuset",
"swi": 11,
"encodings": { "thumb": "DF0B", "arm": "EF0B0000" }
```

### CpuSet control word and guard
```c
// Source: src/cpu.c:42-51
#define GBL_HLE_CPUSET_COUNT_MASK UINT32_C(0x001FFFFF)
#define GBL_HLE_CPUSET_FILL_BIT UINT32_C(0x01000000)
#define GBL_HLE_CPUSET_WIDTH32_BIT UINT32_C(0x04000000)
#define GBL_HLE_CPUSET_GUARD_BASE UINT32_C(0x02000000)
#define GBL_HLE_CPUSET_R3_RESULT UINT32_C(0x170)
```

### Mailbox layout and verdict rules
```c
// Source: include/gamebloke/gamebloke.h:987-999
#define GBL_MAILBOX_ADDRESS UINT32_C(0x03007FC0)
#define GBL_MAILBOX_MAGIC UINT32_C(0x47424C4B)
#define GBL_MAILBOX_VERSION UINT32_C(1)
#define GBL_MAILBOX_COMPLETION_MARKER UINT32_C(0x434F4D50)
typedef enum gbl_mailbox_state {
    GBL_MAILBOX_STATE_ABSENT = 0,
    GBL_MAILBOX_STATE_RUNNING = 1,
    GBL_MAILBOX_STATE_PASS = 2,
    GBL_MAILBOX_STATE_FAIL = 3
} gbl_mailbox_state;
```
A PASS requires magic, version, state 2, non-zero case id, and the completion marker written last (`src/inspect.c:131-181`).

### Evidence manifest skeleton (keys beyond `checks` are discretion)
```json
{
  "schema": "gamebloke.hle-evidence/1",
  "profile": "agb-hle",
  "fixture": {
    "generator": "tests/fixtures/instruction_image.c",
    "artifact": "generated/fixtures/owned-hle-cpuset.gba"
  },
  "agb_profile": {
    "path": "profiles/agb.json",
    "profile_version": 16,
    "sha256": "13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d"
  },
  "checks": [
    "cpu.hle",
    "cpu.hle.determinism",
    "gates.hle.parity.unit",
    "hle.determinism",
    "hle.lint",
    "hle.runner.cpuset",
    "profile.lint.agb-hle",
    "runner.relocation"
  ]
}
```
The digest above is the current `profiles/agb.json`; it is the v16 pin the gate must enforce.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Hardcoded `"bios_provider":"none"` in results | Profile-driven provider from `--profile` | Phase 45 | The result claim now names `hle:cpuset` when the profile does (`runner/result.c:1853-1858`). |
| Core stops every SWI `no-bios-swi` | Opt-in HLE dispatch + CpuSet | Phase 46 | `agb-hle` executes SWI 11; `agb` is byte-identical no-BIOS. |
| Only `bin/gamebloke-run` installed | Add `share/gamebloke/profiles/agb-hle.json` | Phase 47 | Installed consumers can pass `--profile` from the package. |
| Per-phase ad hoc HLE gate lists | `contracts/hle-evidence.json` + inventory gate | Phase 47 | A dropped HLE check fails a public gate. |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The in-process CI test should register the HLE fixture as `synthetic-control-hle-cpuset` to obtain `status=="PASS"`. | Patterns 1-2 | If the planner chooses no control row, the CLI must assert `semantic.state=="pass"` instead of `status=="PASS"`; behavior still proven, wording weaker. |
| A2 | The ARM-only HLE ROM (32-bit copy + 32-bit fill) is sufficient for HLE-08's "Thumb and/or ARM" wording. | Summary | If a reviewer requires Thumb `DF0B` end-to-end, add a second fixture or a Thumb trampoline; layout is feasible but more complex. |
| A3 | The evidence gate's reverse rule (prefix set + exclude control/positive) matches what reviewers mean by "the manifest and CI inventory agree". | Pattern 4 | If "agree" means a different set, adjust the prefix rule; the manifest list itself is the authority. |
| A4 | Adding the profile to the default install component is acceptable for `libretro.package.layout` after updating its expectation. | Pattern 3 | If packaging intends the profile only under a component, relocate the install and update the relocation gate to install that component. |
| A5 | Mailbox case id `4801` (decimal, hex `0x12C1`) is a safe arbitrary value, emitted as the JSON string `"4801"` because `runner/result.c` prints `case_id` with `PRIu32` (decimal). | Pattern 2 | Any non-zero id works; change is cheap, but the fixture write, the in-process assert, and the CLI/relocation `"4801"` string assertions must all change together. |

## Open Questions (RESOLVED)

1. **Should the HLE ROM exercise Thumb `DF0B` in addition to ARM?**
   - What we know: HLE-08 says "Thumb and/or ARM"; Phase 46 unit tests cover both; the real Golden Sun blocker was Thumb.
   - What's unclear: Whether the milestone reviewer treats ARM-only as sufficient.
   - Recommendation: Ship ARM `EF0B0000` first; add a Thumb trampoline as a second scenario if time allows. Do not block the phase on it.
   - Resolved: ARM `EF0B0000` only for Phase 47; no Thumb trampoline this phase.

2. **Should `contracts/hle-evidence.json` be validated by a CMake `-P` validator (like `CheckHleServices.cmake`) as well as the Python gate?**
   - What we know: The context says "A gate compares it to the CI inventory"; one gate is sufficient.
   - What's unclear: Whether Phase 49's docs gate will read it with CMake.
   - Recommendation: Keep the Python gate as the authority for now; a CMake schema validator can be added in Phase 49 without moving the file.
   - Resolved: The hermetic Python gate (`test_hle_evidence.py`) is the sole authority this phase; a CMake schema validator is deferred to Phase 49.

3. **Is the installed profile's `share/gamebloke/profiles/` path stable for a future package layout?**
   - What we know: The context locks this path; no existing `share/gamebloke` install exists.
   - What's unclear: Whether a future libretro/package component wants the same profile.
   - Recommendation: Install once in the default component now; revisit only if packaging splits components.
   - Resolved: Install once in the default component under `share/gamebloke/profiles/`; no component split this phase.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| CMake | configure/install/gates | ✓ | ≥3.25 required | — |
| C17 host compiler | `gbl_instruction_image`, tests | ✓ | host `cc` | — |
| Python 3 | evidence gate | ✓ | ≥3.8 required | — |
| `shasum`/CMake SHA256 | digest assertions | ✓ | — | CMake `file(SHA256)` |
| `clang-21` (asan lane) | asan configure | ✗ locally (known from Phase 46) | — | ci/hygiene lanes cover the new checks; asan runs the extended relocation but is host-limited |

**Missing dependencies with no fallback:** none for ci/hygiene.
**Missing dependencies with fallback:** `clang-21` for the local asan lane; CI provides it.

## Validation Architecture

`workflow.nyquist_validation` is `true` in `.planning/config.json`.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | CTest/CMake + C test binaries (`runner_test`, `determinism_test`) and Python/CMake gates |
| Config file | `CMakeLists.txt`, `tests/core.cmake`, `tests/ci_gates.cmake`, `CMakePresets.json` |
| Quick run command | `cmake --build build/ci --target runner_test gamebloke-run-control && ctest --test-dir build/ci -R '^(runner\.unit|hle\.runner\.cpuset|runner\.relocation|gates\.hle\.evidence)' --output-on-failure` |
| Full suite command | `cmake --workflow --preset ci` (plus `cmake --workflow --preset hygiene`) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| HLE-08 | Owned ROM executes ARM CpuSet through the real runner under `agb-hle`; result reports provider + mailbox PASS + memory effects | integration (in-process) | `ctest --test-dir build/ci -R '^runner\.unit$'` | ✅ extend `tests/runner_test.c` |
| HLE-08 | Same, through the CLI with a real `PASS` status and unsupported/no-HLE controls | integration (CLI) | `ctest --test-dir build/ci -R '^hle\.runner\.cpuset$'` | ❌ Wave 0: `tests/gates/hle_runner.cmake` |
| HLE-08 | Profile installs and survives relocation; relocated runner reads it; claim + semantic effects hold | integration | `ctest --test-dir build/ci -R '^runner\.relocation$'` | ✅ extend `tests/gates/runner_relocation.cmake` |
| HLE-08 | Manifest and CI inventory agree; `agb` v16 profile pin unchanged | gate (hermetic) | `ctest --test-dir build/ci -R '^gates\.hle\.evidence\.unit$'` and hygiene | ❌ Wave 0: `tests/gates/test_hle_evidence.py` |

### Sampling Rate
- **Per task commit:** quick selector above.
- **Per wave merge:** `ctest --test-dir build/ci --output-on-failure`.
- **Phase gate:** `cmake --workflow --preset ci` and `cmake --workflow --preset hygiene` green.

### Wave 0 Gaps
- [ ] `tests/fixtures/instruction_image.c` — `make_hle_cpuset_image` + `generate_all` emission.
- [ ] `CMakeLists.txt` — `owned-hle-cpuset.gba` in `GBL_OWNED_FIXTURE_NAMES`, `-DGBL_CONTROL_HLE_CPUSET_IMAGE`, `GBL_RUNNER_TEST_AGB_HLE_PROFILE`, install rule.
- [ ] `cmake/GenerateFixtureIndex.cmake` — optional `synthetic-control-hle-cpuset` row + `control_checks`.
- [ ] `tests/gates/hle_runner.cmake` — CLI PASS + no-HLE + unsupported controls.
- [ ] `tests/gates/test_hle_evidence.py` — manifest/inventory/pin gate.
- [ ] `contracts/hle-evidence.json` — new contract.
- [ ] `tests/inventory/ci.txt` — `gates.hle.evidence.unit gate,records,unit`; `hle.runner.cpuset gate,hle,integration,runner`.
- [ ] `tests/inventory/hygiene.txt` — `gates.hle.evidence.unit gate,records,unit`.
- [ ] Update exact-layout assertions: `tests/gates/runner_relocation.cmake:53`, `tests/gates/libretro_package.cmake:115-117`.
- [ ] Framework install: none.

## Security Domain

`security_enforcement` is enabled at ASVS level 1.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No auth surface; local CLI gate. |
| V3 Session Management | no | No sessions. |
| V4 Access Control | no | No multi-user access control. |
| V5 Input Validation | yes | Runner profile reader is bounded and grammar-checked (`runner/run.c:2039-2065`, `cmake/CheckContract.cmake:126-144`); the evidence gate must reject duplicate/unknown JSON keys and non-`[A-Za-z0-9_.-]` ids. |
| V6 Cryptography | no | SHA-256 is used only as an identity/digest, not as a secret; never hand-roll. |

### Known Threat Patterns for this stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Tampering with the installed profile between install and run | Tampering | Relocation gate compares installed profile bytes to source and asserts both build-tree and relocated runner JSON are byte-identical. |
| Dropping an HLE check from CI silently | Repudiation/Tampering | `contracts/hle-evidence.json` + `gates.hle.evidence.unit` fail when a listed check is absent from `tests/inventory/ci.txt`; negative controls prove teeth. |
| Enabling HLE through a crafted provider spelling | Elevation of privilege | Exact-token mapping `hle:cpuset` only (`runner/run.c:473-485`); profile grammar is anchored (`cmake/CheckContract.cmake:126-144`). |
| Path traversal via install or result paths | Tampering | CMake install destination is fixed; the relocation gate rejects absolute-path leaks in result/trace (`runner_relocation.cmake` leak loop). |
| Private/BIOS content entering public CI | Information disclosure | Fixture is generated from owned C17 code; profile is `hle:cpuset`, no BIOS file; existing signature/hygiene gates remain. |
| Untrusted JSON duplicate keys in the new contract | Tampering | Python gate uses `object_pairs_hook` to reject duplicates (the repo's `GblJson` does the same for CMake consumers). |

## Sources

### Primary (HIGH confidence — read this session)
- `tests/fixtures/instruction_image.c:7-17,148-205,560-565,616-752` — owned image builder and `owned-arm-swi.gba` generation.
- `CMakeLists.txt:323-326,390-391,409-451,570-604,632,641-659` — fixture generation, index wiring, runner install, test defines.
- `tests/runner_test.c:22-26,379-420,5583-5620,5636-5700,6230-6245,6270-6280` — runner test harness, profile helpers, existing HLE dispatch test, suite count.
- `tests/determinism_test.c:845-862` — consumer-only fixture read (corrects the context citation).
- `tests/gates/runner_relocation.cmake:24-56,58-280,396-404` — install/relocate gate.
- `tests/core.cmake:86-108` — relocation registrations.
- `tests/ci_gates.cmake:47-60` — parity-gate registration pattern.
- `cmake/GblTests.cmake:19-69`; `cmake/InventoryCompare.cmake:1-58` — exact inventory line format and compare.
- `cmake/GenerateFixtureIndex.cmake:178-213,444-498`; `cmake/CheckManifest.cmake:230-237` — control index rows, digest checks, mailbox default.
- `tests/gates/runner_metadata.cmake:114-150` — control-manifest label/rights assertions.
- `tests/gates/libretro_package.cmake:98-118` — exact default-install layout.
- `runner/run.c:473-485,1885-1931,2039-2065,2340-2346` — provider mapping, stop classification, profile reader, mask application.
- `runner/result.c:1853-1858,1945-1951` — claim and semantic JSON emission.
- `runner/main.c:693-698,890` — `--profile` parsing and PASS-only exit 0.
- `src/cpu.c:32-51,2542-2654` — HLE cycle policy, CpuSet plan/guard/effects, SWI dispatch.
- `include/gamebloke/gamebloke.h:598-624,987-1012,1024-1028` — stop enum, HLE mask seam, mailbox.
- `contracts/hle-services.json:5-23` — service identity and semantics.
- `profiles/agb.json:1-10`; `profiles/agb-hle.json:1-11` — v16 pin and opt-in lineage.
- `tests/inventory/{ci,hygiene,asan}.txt` — current rows and lane membership.
- `CMakePresets.json:119-125` — hygiene label filter.
- `shasum -a 256 profiles/agb.json` — `13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`.

### Secondary (MEDIUM confidence)
- `docs/evidence-contract.md` — claim tuple and BIOS provider grammar (consistent with the code read above).

### Tertiary (LOW confidence)
- None. No external web sources were needed; all claims are grounded in the current tree.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new packages; tools are repo-pinned.
- Architecture: HIGH — producer/consumer, runner, install, and inventory paths were read directly.
- Pitfalls: HIGH — each pitfall is tied to a specific gate or assertion in the tree; the Thumb-vs-ARM recommendation is MEDIUM (an implementation choice).

**Research date:** 2026-12-09
**Valid until:** 2026-12-16 (fast-moving phase; re-verify if `runner.relocation`, `GenerateFixtureIndex`, or the inventory files change).
