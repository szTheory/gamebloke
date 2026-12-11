# Phase 55: Re-profile, jsmolka, libfuturo, and Close-out - Research

**Researched:** 2026-12-10
**Domain:** Local-only characterization lanes (post-fix re-profile, jsmolka pass counts, libfuturo RGB24 prototype) plus the v15.0 evidence-ceiling close-out
**Confidence:** HIGH for the in-repo harnesses, record-gate patterns, archive restore, and inventory mechanics; MEDIUM for the jsmolka pass-count values (research-derived at the pinned revision, not re-derived this session); LOW for the exact post-fix numbers (they must be measured, never guessed)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Re-profile
- Reuse the existing phase41/43 harnesses and `sample(1)`; bind the measured rate to the exact fixture, build, profile, and guest-work counters, and report it against 59.737 Hz.
- Report characterization-only: no speed threshold, no pass/fail, and no delta across different workloads.

#### jsmolka
- Use `scripts/run-local-cpu-suites.sh`, `scripts/derive-local-jsmolka.py`, and `tests/gates/jsmolka_case.cmake`; report pass counts derived from a source-bound table ("passed before a named profile stop"), not a full-suite pass.
- Keep the lane local-only; it is not a CI gate and makes no compatibility claim.

#### libfuturo
- Restore the Phase 21 archive directory from `gsd/v4.0-audio` (commit `a72dd49c`) and validate the prototype against its archived literals.
- Implement only a thin BGR555LE to RGB24 prototype (stride 720, extent 115,200, the same `expand5` as the Libretro adapter). No link, vendored header, GBA profile, or extension-request filing.

#### Close-out
- State the exact evidence ceiling: keep the `agb` v16 evidence and claim no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation.
- Record the open owner gates (real-time target, libfuturo extension-request filing, license/publication) and the deferred HLE-25 owner session. Make no tag, release, or publication.
- Record the Phase 54 replay record's commercial-title filename as an explicit open policy question; no ROM bytes, digest, or private path is committed.

### Decided autonomously
- [Re-profile] Q: "Which harnesses?" → Selected: "Reuse phase41/43 harnesses and `sample(1)`; bind the rate to the exact fixture/build/profile/counters" — cheap to undo: local characterization only.
- [Re-profile] Q: "Threshold?" → Selected: "No speed threshold; report the measured rate against 59.737 Hz" — cheap to undo: characterization-only by owner decision.
- [jsmolka] Q: "Pass-count basis?" → Selected: "Source-bound table, 'passed before a named profile stop'; not a full-suite pass" — cheap to undo: local-only lane.
- [jsmolka] Q: "CI gate?" → Selected: "No — local lane only" — cheap to undo: not a CI gate by requirement.
- [libfuturo] Q: "Literal source?" → Selected: "Restore the Phase 21 archive from `gsd/v4.0-audio` and validate against its literals" — cheap to undo: archive restoration is reversible.
- [libfuturo] Q: "Integration depth?" → Selected: "Thin BGR555LE to RGB24 prototype; no link, vendored header, GBA profile, or filing" — cheap to undo: prototype only.
- [Close-out] Q: "Claims?" → Selected: "Exact evidence ceiling; keep `agb` v16 evidence; no tag/release/publication" — cheap to undo: docs-only.

### Claude's Discretion
- Exact lane report filenames, the jsmolka table format, the libfuturo prototype file name, and close-out wording, following existing conventions.

### Deferred Ideas (OUT OF SCOPE)
- A real-time target and regression bar (owner gate).
- Filing libfuturo extension requests (owner gate; external publication).
- Any tag, release, or publication (owner gate; no root LICENSE).
- Resolving the Phase 54 replay filename policy (recorded open question).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-27 | A post-fix re-profile reuses the existing harnesses and reports the measured rate against 59.737 Hz, bound to the exact fixture, build, profile, and guest-work counters; there is no speed threshold. | Pattern 1 (phase41/43 commands, receipt fields, rate math, prior evidence paths); Pattern 6 (local-vs-CI); Validation Architecture |
| HLE-28 | A jsmolka local lane reports pass counts derived from a source-bound table ("passed before a named profile stop"), not a full-suite pass, and is not a CI gate. | Pattern 2 (pinned revision, derived ROMs, count table, exact phrasing); Pattern 6 (record gate vs lane); Validation Architecture |
| HLE-29 | A thin libfuturo adapter prototype converts BGR555LE to RGB24 (stride 720, extent 115,200) and validates against the archived Phase 21 literals after restoring the archive; no link, vendored header, GBA profile, or extension-request filing. | Pattern 3 (archive restore, conversion, literals, tail preservation); Pattern 6; Validation Architecture |
| HLE-30 | Docs and the milestone record state the exact evidence ceiling, keep the `agb` v16 evidence, and claim no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation. | Pattern 4 (ceiling record + hermetic gate); Pattern 5 (close-out record and state updates); Validation Architecture |
</phase_requirements>

## Summary

Phase 55 is an evidence-and-documentation phase, not a runtime-behavior phase. It runs three local-only lanes (post-fix re-profile, jsmolka pass counts, libfuturo RGB24 prototype) and closes v15.0 with a tracked evidence ceiling. Nothing in this phase should add a CI speed gate, a jsmolka CI lane, a libfuturo dependency, a tag, a release, or a publication.

The in-repo seams already exist and were read this session:

- **Re-profile:** `tests/gates/phase41_measure.py` measures the in-game Arkanoid workload with matched ABBA pairs; `tests/gates/phase43_profile.py capture` samples the same Release driver with macOS `sample(1)` at 1 ms. Both are local-only because the fixture lives in ignored `private/`, and both refuse in a fresh clone with `private-evidence-missing`. The fixture is present locally and its SHA-256 matches the pinned `b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`. The pinned ARM toolchain is **not** installed on this host (`toolchain: install-missing`), so the diagnostics-arm driver must be built after `sh scripts/fetch-toolchain.sh --root build/toolchains` (network) or the lane is deferred with that fact recorded.
- **jsmolka:** `scripts/run-local-cpu-suites.sh` fetches the three pinned ROMs into ignored `.fixtures/jsmolka/`, derives deterministic direct-start variants with `scripts/derive-local-jsmolka.py`, and runs `tests/gates/jsmolka_case.cmake` at revision `a7113b67e63f83a9b321696ddd7042ccfad6c881`. The lane already refuses hosted CI. The pass counts are research-derived at the pinned revision (ARM 91 before the named stop at test 234; Thumb 102 before the named stop at test 227; memory 13/13) and must be bound to a tracked source-bound table, not hard-coded as an unbound number.
- **libfuturo:** the Phase 21 archive is absent from `main`. The CONTEXT names commit `a72dd49c`, but that commit's manifest still references the old `.planning/phases/...` notice path and **fails** the current `--archive-preflight`. The branch tip `gsd/v4.0-audio` (`614d1c10`, manifest SHA-256 `ffddc8684634d1f34c3584d38215cce7ddf6268f9aa282eb8057c2d953a24cc7`) restores and passes `phase21-archive: references verified`. Use the tip, not `a72dd49c`. The local libfuturo checkout is at HEAD `34b77498...`, not the research's `3ff0dae...`; re-read and record the actual commit used.
- **Close-out:** the v14 precedent is `docs/v14.0-evidence-ceiling.md` plus the hermetic `gates.phase49.evidence.unit`, registered in the ci+hygiene block of `tests/ci_gates.cmake` and listed in both inventories. Phase 55 mirrors that structure with a v15 ceiling record, a v15 evidence gate, and a `55-CLOSE-OUT.md` record. The Phase 54 replay ended `HARNESS_FAIL`/`cpu-time-refused` at `759,909` cycles with a valid frame at epoch 2 and **no recorded next stop**; the close-out must state that honestly and leave HLE-25 (`blocking-human`) open.

**Primary recommendation:** Add one v15 evidence-ceiling doc plus one hermetic `gates.phase55.evidence.unit` (ci+hygiene) that checks the exact ceiling phrases, the `agb` v16 pin, the docs overclaim audit, and the three local-lane records; add one small owned-synthetic conversion test for the libfuturo `expand5`/RGB24 path; run the three local lanes on the current build (installing the pinned toolchain and restoring the Phase 21 archive from the branch tip first); and write `55-REPROFILE.md`, `55-JSMOLKA.md`, `55-LIBFUTURO.md`, `55-CLOSE-OUT.md` plus the `docs/verification.md`/`docs/jsmolka-source-audit.md` updates. No new package, no new CI lane for the local suites, no speed threshold, no tag/release/publication.

## Project Constraints (from CLAUDE.md)

`./.claude/CLAUDE.md` points to the root `AGENTS.md`; the following directives bind this phase:

- **Rights:** no commercial ROMs, Nintendo BIOS bytes, private saves, credentials, or unlicensed test content in source control or public CI. Record each fixture's source, revision, build recipe, digest, license, notices, BIOS requirements, and permitted use. A matching hash proves identity, not redistribution rights.
- **Local-only content:** the jsmolka ROMs carry Nintendo logo bytes and remain local-only; the Golden Sun replay and Phase 21 diagnostic remain local/private. Do not commit, upload, or run them in public CI.
- **One canonical machine:** use the existing core/API; the libfuturo prototype is a thin adapter, not a second core or a new module.
- **Dependency discipline:** no new package. The libfuturo header stays an external read-only reference; do not vendor it or link the library.
- **Evidence separation:** keep guest progress, emulated time, logical input, raw video, raw audio, and host presentation separate. Do not infer presentation, playability, real-time behavior, compatibility, accuracy, or BIOS equivalence from a boot, title, hash, or screenshot.
- **Verification:** target zero owner UAT for objectively machine-checkable behavior. Automate the hermetic record/behavior gates. Keep human verification for subjective/authority judgments (presentation, playability, physical hardware, rights, publication) as `blocking-human`.
- **Canonical lane:** `cmake --workflow --preset ci` is the local gate. Every important gate needs a meaningful negative control; missing and skipped checks must be visible.
- **No publication:** no tag, release, package publication, libfuturo extension-request filing, or other external publication. These remain owner gates.
- **Evidence ceiling:** every result says exactly what it proves and what it does not. No compatibility, accuracy, playability, real-time, presentation, or Nintendo BIOS equivalence claim.
- **Milestone boundary:** refresh the rolling roadmap and retain high-signal lessons with provenance; keep owner decisions, observations, measurements, inferences, recommendations, and unknowns distinct.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|--------------|----------------|-----------|
| Post-fix re-profile measurement | Local host/build (`phase41_measure.py`, `phase43_profile.py`, `sample(1)`) | Tracked record + hermetic gate | The private fixture and host timing cannot run in public CI; only the sanitized record and its arithmetic are checked. |
| jsmolka pass counts | Local lane (`run-local-cpu-suites.sh` → `jsmolka_case.cmake`) | Tracked source-bound table + record gate | The ROMs are local-only; the table is bound to the pinned revision and stop tests, and the gate checks the phrasing/counts without running ROMs. |
| libfuturo BGR555LE→RGB24 conversion | Prototype (pure C conversion function) | Hermetic conversion test + local full validation | The conversion is deterministic and owned-synthetic; the archive literals validate the full path locally. |
| Phase 21 archive restore | Tracked `.planning/milestones/v5.0-phases/...` | `check-installed-consumer.sh --archive-preflight` | The archive is planning evidence; the preflight validates internal references without network. |
| v15.0 evidence ceiling | Tracked Markdown (`docs/v15.0-evidence-ceiling.md`) | Hermetic Python gate in ci+hygiene | The record is untrusted text; the gate pins phrases, the `agb` v16 profile, and the non-claims. |
| Close-out record and state | Tracked Markdown + `REQUIREMENTS.md`/`ROADMAP.md`/`STATE.md` | Milestone audit (separate command) | Phase 49 convention: the phase writes its close-out record; `/gsd-audit-milestone` audits the milestone. |
| CI registration and inventory | `tests/ci_gates.cmake`, `tests/inventory/*.txt` | Configure-time `gbl_inventory_compare` | Registration and sorted inventory rows must agree or configure fails. |

## Standard Stack

### Core

No new runtime dependency, package, or tool is added. The phase reuses:

| Tool | Version (this host) | Purpose | Why Standard |
|------|---------------------|---------|--------------|
| CMake | 4.4.3 (floor 3.25) | Build, configure, gate scripts | Existing canonical lane. |
| Ninja | 1.13.2 | Build generator | Existing presets. |
| Apple clang | 21.0.0 (clang-2100.1.1.101) | Host C17 build (prototype/conversion test) | Existing host compiler. |
| Python | 3.15.2 (floor 3.8) | Record gates, harnesses | Standard library only. |
| macOS `sample(1)` | `/usr/bin/sample` (Xcode CLT) | 1 ms exclusive sampling | Existing phase43 harness. |
| Pinned ARM toolchain | 15.2.1-1.1 (not installed here) | `diagnostics-arm` driver build | Required by phase41/43; install with `sh scripts/fetch-toolchain.sh --root build/toolchains`. |
| libfuturo public header | Local checkout HEAD `34b77498...` (research target `3ff0dae...`) | Read-only format reference (`LF_VIDEO_RGB24 = 2`) | No link, no vendored header. |

### Supporting

| Tool | Version | Purpose | When to Use |
|------|---------|---------|-------------|
| `git` | host | Restore the Phase 21 archive; no-tag/release checks | Close-out and archive restore. |
| `gh` | host CLI | `gh release view` / `gh release list` no-release check | Close-out; verify auth first. |
| `shasum` / `sha256sum` | host | Fixture/profile/archive digests | Record binding. |
| `cmake -P` | 4.4.3 | Hermetic CMake gate scripts | Conversion test and archive preflight. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Existing phase41/43 harnesses | A new benchmark framework (Google Benchmark, Tracy, gperftools) | Rejected: changes code generation, adds a dependency, and no speed gate exists. |
| Existing jsmolka CMake gate | A new parser/framework or devkitARM rebuild | Rejected: the pinned prebuilt ROMs and the existing gate already run the suites; only count reporting is new. |
| Same `expand5` as the Libretro adapter | A new conversion library or libfuturo link | Rejected: the three-line expansion is the established host conversion; a link adds no proof value. |
| Hermetic Python record gates | Running the private lanes in CI | Rejected: the fixture/ROMs are rights-bearing/local-only; CI checks the sanitized record only. |
| Restore the archive at `a72dd49c` | Restore the branch tip `614d1c10` | **Required:** `a72dd49c`'s manifest references the old notice path and fails `--archive-preflight`. |

**Installation:** none. No `npm`, `pip`, `cargo`, or system package is added.

## Package Legitimacy Audit

**No external packages are installed or linked in this phase.** The only external artifacts are:

- The Phase 21 planning archive, restored from the repository's own `gsd/v4.0-audio` branch (tracked planning text, not a package).
- The jsmolka ROMs, already present in the ignored local `.fixtures/jsmolka/` and pinned by the existing manifest/audit; not fetched by this phase.
- The libfuturo header, read-only at the external checkout; **not** vendored, linked, installed, or published.

Therefore the package-legitimacy gate does not apply. If a plan proposes adding any package (including a Python package or a C library), refuse it and use the standard library or an existing in-repo helper.

## Architecture Patterns

### System Architecture Diagram

```text
                    +--------------------------------------+
                    |  local host (macOS arm64)            |
                    |                                      |
 private/ --------->| phase41_measure.py  --(ABBA)-->      |
 fixture             |   rkanoid_measure (Release)         |--> measurement.json (private)
                    |                                      |
 private/ --------->| phase43_profile.py capture           |
 fixture             |   sample(1) 1 ms -> capture.json     |--> capture.json (private)
                    +------------------+-------------------+
                                       |
                                       | sanitized fields only
                                       v
                    +--------------------------------------+
                    | tracked records                      |
                    |  55-REPROFILE.md                     |
                    |  55-JSMOLKA.md                       |
                    |  55-LIBFUTURO.md                     |
                    |  docs/v15.0-evidence-ceiling.md      |
                    |  docs/verification.md updates        |
                    +------------------+-------------------+
                                       |
                                       | hermetic text/behavior checks
                                       v
                    +--------------------------------------+
                    | CI / hygiene                         |
                    |  gates.phase55.evidence.unit         |
                    |  libfuturo.rgb24 (owned synthetic)   |
                    |  inventory reconciliation            |
                    +--------------------------------------+

 .fixtures/jsmolka/ --> run-local-cpu-suites.sh --> jsmolka_case.cmake
        (local only)         (refuses hosted CI)         |
                                                         v
                                          tracked source-bound count table
                                          "passed before a named profile stop"

 gsd/v4.0-audio tip --> restore .planning/milestones/v5.0-phases/21-... --> --archive-preflight
                                                         |
                                                         v
                                          local prototype validation against
                                          archived BGR555/guest literals
```

### Recommended Project Structure

```text
examples/libfuturo-adapter/
├── CMakeLists.txt        # local-only project; links gamebloke::api (driver only)
├── convert.c             # pure BGR555LE -> RGB24 function (no libfuturo link)
├── convert.h             # fixed width/stride/extent constants
└── main.c                # local driver: load Phase 21 diagnostic, read video, validate literals

tests/gates/
├── phase55_evidence.py   # v15 ceiling + lane-record hermetic gate
├── test_phase55_evidence.py
├── libfuturo_rgb24.cmake # compiles convert.c + test main, checks vectors (owned synthetic)
└── libfuturo_rgb24_test.c

.planning/workstreams/bios-less-service-path/phases/55-.../
├── 55-REPROFILE.md
├── 55-JSMOLKA.md
├── 55-LIBFUTURO.md
└── 55-CLOSE-OUT.md

docs/
├── v15.0-evidence-ceiling.md
├── verification.md       # post-fix re-profile, jsmolka counts, libfuturo section
├── verify.md             # lane table / local commands
├── jsmolka-source-audit.md  # source-bound pass-count table
├── evidence-contract.md  # v15 ceiling cross-link
└── profile-agb-hle.md    # v15 ceiling cross-link
```

### Pattern 1: Post-fix re-profile with the existing phase41/43 harnesses

**What:** Re-run the in-game Arkanoid workload on the current Release build (which already contains the two v13 fixes) and record the measured rate, the exact fixture/build/profile/counters, and the post-fix leaf profile. No threshold, no pass/fail, no cross-workload delta.

**When to use:** HLE-27. The lane is local-only because the fixture is in ignored `private/`.

**Exact inputs and evidence paths (read this session):**

- Fixture: `private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin`
  - `FIXTURE_RELATIVE = ("private/phase35-matched-release-baseline/evidence/fixture/"`
    `"rkanoid-fast-smoke.bin")` `[VERIFIED: tests/gates/phase41_measure.py:52-53]`
  - `FIXTURE_SHA256 = "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48"` `[VERIFIED: tests/gates/phase35_benchmark.py:40]`
  - Local file present, `shasum -a 256` = the same digest `[VERIFIED: shasum output]`.
- Build: `DEFAULT_BUILD_DIR = "build/diagnostics-arm"` `[VERIFIED: tests/gates/phase41_measure.py:51; tests/gates/phase43_profile.py:43]`
- Evidence roots:
  - `DEFAULT_EVIDENCE_ROOT = "private/phase41-measurement/evidence"` `[VERIFIED: tests/gates/phase41_measure.py:50]`
  - `DEFAULT_EVIDENCE_ROOT = "private/phase43-profile/evidence"` `[VERIFIED: tests/gates/phase43_profile.py:42]`
- Prior accepted receipts (local, ignored):
  - `private/phase41-measurement/evidence/run-20261205T223514Z-dd749276/measurement.json`
  - `private/phase43-profile/evidence/run-20261206T025249Z-82d70a20/capture.json` (and the other capture runs)
  - `private/phase43-profile/evidence/run-20261206T042025Z-07134895/compare.json` — result `improvement-verified`, baseline `584a179...`, candidate `d633eff...` `[VERIFIED: python3 read of compare.json]`
- The two v13 fixes are present in the current tree via PR #23 (`4edcb491`): `gbl_machine_time_preview_assign` and `gbl_machine_time_preview_reset` exist in `src/machine.c:3061,3793` and are called from `src/cpu.c:4988,5104,6295-6296` `[VERIFIED: grep + git show 24870e5/d633eff]`. The individual commits `24870e5`/`d633eff` are not ancestors of HEAD because PR #23 was merged; do not use `git merge-base --is-ancestor` to prove presence. Use the code or `git log --oneline --grep`.

**Exact commands:**

```sh
# One-time prerequisite: install the pinned ARM toolchain (network).
sh scripts/fetch-toolchain.sh --root build/toolchains

# Build the diagnostics-arm tree and the measurement/witness drivers.
cmake --preset diagnostics-arm
cmake --build --preset diagnostics-arm --target rkanoid_measure rkanoid_witness

# Rate + guest-work counters (short in-game window, epoch 10).
python3 -B tests/gates/phase41_measure.py measure
python3 -B tests/gates/phase41_measure.py validate --kind measurement \
  --receipt private/phase41-measurement/evidence/RUN/measurement.json --require-files

# Post-fix leaf profile (long window, epoch 190, 3 captures).
python3 -B tests/gates/phase43_profile.py capture --captures 3
python3 -B tests/gates/phase43_profile.py validate-receipt --receipt RECEIPT --require-files
```

The `measure` command builds `rkanoid_measure` and `rkanoid_witness` itself if `--build-dir` points at a configured Release tree; the explicit build above makes the toolchain prerequisite visible. `phase41_measure.py measure` defaults to `--pairs 6`, `--timeout 30`; `phase43_profile.py capture` defaults to `--captures 2` (use `--captures 3` to match the Phase 43 decision), `--last-epoch 190`, `--timeout 180` `[VERIFIED: tests/gates/phase41_measure.py:1479-1484; tests/gates/phase43_profile.py:1879-1886]`.

The tracked-docs convention is explicit: "This table is the only place measured numbers are written into tracked documentation or code; the receipt holds them in the ignored tree." `[VERIFIED: docs/verification.md:643-644]`. Put the post-fix rate/leaves in `docs/verification.md` (and the sanitized counters in `55-REPROFILE.md`); keep the raw receipts in `private/`.

**What the record must contain (source-bound):**

- Fixture path + SHA-256 (`b04e9232...`).
- Build commit, `CMAKE_BUILD_TYPE=Release`, driver SHA-256 and Mach-O UUID, `task_driver_sha256` (the harness script digest).
- Profile: `agb`, `direct-start`, `bios: none`, `cartridge: rom-only`, `save: none` (the receipt's `workload.profile`).
- Guest-work counters: `image_sha256`, `events_sha256`, `epoch_reached`, `final_cycles`, `retired_instructions`, `frame_sha256`, `ram_sha256` (the receipt's `guest_work`).
- Measured rate: `guest_fps` median/min/max and `realtime_ratio` median/min/max from the phase41 `variants` object; the exact window (`workload.window`).
- Post-fix leaves: the top exclusive leaves from the phase43 `captures[].leaves` (symbol, image, count, total, percent) and the capture count.
- The receipt run directory and digest; raw receipts stay in `private/`.

**Rate math and the 59.737/59.7275 discrepancy:**

`phase41_measure.py` computes `guest_fps = cycles / frame_cycles * 1e9 / elapsed_ns` and records `realtime_context.realtime_frame_rate_context_only = 59.7275` `[VERIFIED: tests/gates/phase41_measure.py:531-533,622-625]`. The exact derived rate is `16,777,216 / 280,896 = 59.72750... Hz`; `profiles/agb.json` pins `master_clock_hz.value = 16777216` and `cycles_per_frame.value = 280896` `[VERIFIED: profiles/agb.json:11-20,58]`, and `docs/profile-agb.md` says the printed rate is "about 59.7275 Hz (INF)" `[VERIFIED: docs/profile-agb.md:83-84]`. GBATEK's printed 59.737 Hz is the nominal value used in the requirement; the repository's own research records it as inexact (`59.737 Hz printed, 59.7275 Hz actual`) `[CITED: .planning/research/SUMMARY.md:208; .planning/research/ARCHITECTURE.md:25]`.

**Recommendation:** Report the measured `guest_fps` against the exact derived `59.7275 Hz` and include one line naming the requirement's `59.737 Hz` as the nominal GBATEK value. Do not present 59.737 as an exact derived constant, and do not compute a new speedup/delta. The phase43 `compare` already established the same-workload fix gains (`improvement-verified`); the re-profile is a new dated characterization, not a second verdict.

**Do not run `phase43_profile.py decide` unless the owner asks for a new bounded-fix decision.** The `decide` subcommand produces a `promote`/`no-cheap-win` verdict and writes a tracked decision record; Phase 55 is characterization-only. Running `capture` and reporting the leaves is sufficient.

### Pattern 2: jsmolka pass-count lane and source-bound table

**What:** Run the existing local jsmolka lane on the default `agb` profile, then report per-suite pass counts as "passed before a named profile stop", never as a full-suite pass. The lane stays local-only; a hermetic record gate may check the tracked table/phrasing, but the ROM execution is not a CI gate.

**When to use:** HLE-28.

**Pinned source and lane facts:**

- Revision: `set(commit "a7113b67e63f83a9b321696ddd7042ccfad6c881")` `[VERIFIED: tests/gates/jsmolka_case.cmake:10]`.
- ROM pins and derived digests `[VERIFIED: tests/gates/jsmolka_case.cmake:18-25]`:
  ```cmake
  set(rom_sha256
    77ee88662552bdc885c1080c0172ff119d54db791bd73b21808cf1ff1fe5b40e
    b5cb2291df4ab314b31c598acd9bff2ccfa0b38efff29daadfe97422ce369b67
    21024fb6aae6343f5f0466dd54e3149de1fbeb23f78e7d85a015c983684d2f87)
  set(derived_sha256
    09e9a33570f5461108ee6d1a8fcab89cdfbee518d8680ab9d3ded08574603e57
    1f9663c94b79a83213841dae656139c33c5a75193969defee08271ce2a97100b
    f710599178269914ab0edf5b462df01a2d851f68eaa190378de636b4fa45dcb5)
  ```
- Eval addresses and registers `[VERIFIED: tests/gates/jsmolka_case.cmake:27-29]`:
  ```cmake
  set(addresses 0x08001D4C 0x08000934 0x08000350)
  set(registers 12 7 12)
  ```
- Budget: `set(cycle_limit 50000000)` and `set(process_timeout 30)` `[VERIFIED: tests/gates/jsmolka_case.cmake:580-581]`.
- Hosted CI refusal: the script scans `CI`, `GITHUB_ACTIONS`, etc. and prints `local-cpu-suites: public-ci-refused` with exit 2 `[VERIFIED: scripts/run-local-cpu-suites.sh:49-57]`.
- Local command: `sh scripts/run-local-cpu-suites.sh --fetch --build-dir build/ci`; without `--fetch` it uses the existing `.fixtures/jsmolka/` and reports each missing suite as `MISSING` `[VERIFIED: docs/verify.md:146,172-218]`.
- The three ROMs are present locally in `.fixtures/jsmolka/` (`arm.gba`, `thumb.gba`, `memory.gba`) `[VERIFIED: ls]`.

**Named profile stops (source audit):**

- ARM test 234 in `arm/data_processing.asm` contains opcode `0xE15FF000` (`cmp pc, pc, r0`); the current CPU profile stops it as UNPREDICTABLE.
- Thumb memory test 227 in `thumb/memory.asm` contains opcode `0xC800` (`ldm r0!, {}`); the profile stops it as UNPREDICTABLE.
- The memory suite reaches its evaluator and reports zero.
`[VERIFIED: docs/jsmolka-source-audit.md:90-105]`

**Pass-count table (research-derived at the pinned revision):**

| Suite | Test labels | Current outcome | Passed before the stop |
|---|---:|---|---:|
| ARM | 183 | Named profile stop at test 234 (`CMP` with Rd=PC, `0xE15FF000`) | 91 |
| Thumb | 109 | Named profile stop at test 227 (empty `LDM`, `0xC800`) | 102 |
| Memory | 13 | All tests pass (result register zero) | 13 |
`[CITED: .planning/research/v15.0-first-visible-session/STACK.md:210-216; SUMMARY.md:361-362]`

These counts are research-derived, not re-derived this session. The plan must bind them to a tracked source-bound table (revision + source paths/digests + stop tests/opcodes) in `docs/jsmolka-source-audit.md` or a `55-JSMOLKA.md` record, and the gate must check the table and the phrasing. Do not hard-code an unbound number in the record.

**What the lane report must say:**

- "ARM: 91 passed before the named profile stop at test 234 (`0xE15FF000`); 143 test labels after the stop were not run."
- "Thumb: 102 passed before the named profile stop at test 227 (`0xC800`); 7 test labels after the stop were not run."
- "Memory: 13/13 passed; the result register was observed zero."
- Explicitly: "This is not a full-suite pass and makes no compatibility or hardware-accuracy claim."

**What the lane must not do:** skip the stop tests, edit upstream test bodies, count a stop as PASS, run under `agb-hle` (that changes SWI behavior and is not comparable), add the lane to CI, or claim a clean suite pass.

**Important distinction:** the requirement "not a CI gate" applies to the jsmolka **lane**. A hermetic `gates.phase55.evidence.unit` that reads the tracked table and refuses a full-suite overclaim is a record gate, not the lane; it is allowed and desirable.

### Pattern 3: libfuturo thin RGB24 prototype and Phase 21 archive restore

**What:** Restore the Phase 21 archive, then build a thin local prototype that reads the Phase 21 diagnostic's 76,800-byte BGR555LE frame through `gbl_v1_read_video`, converts it to RGB24 (stride 720, extent 115,200) with the same `expand5` as the Libretro adapter, and validates the archived literals. No libfuturo link, no vendored header, no GBA profile, no extension-request filing.

**When to use:** HLE-29.

**Archive restore — use the branch tip, not `a72dd49c`:**

The CONTEXT names `a72dd49c`, but that commit's `fixture-manifest.json` still references the old notice path `.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-DIAGNOSTIC-NOTICE.md`. Restoring it and running the current preflight fails:

```text
CMake Error at .../scripts/check-installed-consumer.cmake:675 (message):
  invalid notice reference in .../fixture-manifest.json:
  .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-DIAGNOSTIC-NOTICE.md
EXIT=1
```
`[VERIFIED: temp worktree restore of a72dd49c + --archive-preflight]`

The branch tip `gsd/v4.0-audio` (`614d1c10`) has the updated notice path and passes:

```text
phase21-archive: references verified
EXIT=0
```
`[VERIFIED: temp worktree restore of gsd/v4.0-audio + --archive-preflight]`

The tip manifest SHA-256 is `ffddc8684634d1f34c3584d38215cce7ddf6268f9aa282eb8057c2d953a24cc7`; the `a72dd49c` manifest is `4b1cc7c008d886c97d2b355f8041a55480b353d7baf94121d28d48299463c61c` `[VERIFIED: git show ... | shasum -a 256]`.

**Restore command:**

```sh
git checkout gsd/v4.0-audio -- \
  .planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit
sh scripts/check-installed-consumer.sh --archive-preflight
```

This adds the archive as tracked planning text under `.planning/milestones/v5.0-phases/...`. `.planning` is tracked (not gitignored); the directory is a planning record, not private evidence. If the owner prefers not to commit the archive, restore it to an ignored local path and bind the prototype to the tracked literals in `examples/installed-consumer/consumer.c` and the archived manifest — but the requirement says "after restoring the archive", so the tracked restore is the recommended path.

**Archived literals (read via `git show gsd/v4.0-audio:...`):**

- Fixture identity: 1,024 bytes, SHA-256 `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`.
- Guest terminal: 197,285 cycles, 17,957 retired instructions, 385 stereo audio frames / 1,540 bytes.
- BGR555LE frame: 76,800 bytes; row 1 at byte 480 is `1f 00 e0 03 00 00` (pixels 31, 992, 0).
- RGB24 row 1 at byte 720: `ff 00 00 00 ff 00 00 00 00`.
- Full RGB24 frame: 115,200 bytes, stride 720.
- Mid-value vector: BGR555 `0x0010` (red 16) -> RGB24 `84 00 00`.
`[CITED: .planning/research/v15.0-first-visible-session/STACK.md:110-120; archived fixture-manifest.json via git show]`

**Conversion (same as the Libretro adapter):**

The adapter's `gbl_retro_expand_5` is:

```c
static uint8_t gbl_retro_expand_5(uint16_t component)
{
    return (uint8_t)((component << 3u) | (component >> 2u));
}
```
`[VERIFIED: adapters/libretro/gamebloke_libretro.c:302-305]`

The adapter decodes BGR555 as `red = bgr555 & 31`, `green = (bgr555 >> 5) & 31`, `blue = (bgr555 >> 10) & 31`, then writes `(red << 16) | (green << 8) | blue` into an XRGB8888 buffer `[VERIFIED: adapters/libretro/gamebloke_libretro.c:307-330]`. The libfuturo prototype writes the same R/G/B bytes in order at stride 720 (three bytes per pixel), not XRGB8888.

**Prototype shape:**

- `convert.c` / `convert.h`: a pure function `gbl_rgb24_from_bgr555(const uint8_t *src, size_t src_bytes, uint8_t *dst, size_t dst_capacity, size_t *dst_extent)` with fixed `width=240`, `height=160`, `src_stride=480`, `dst_stride=720`, `dst_extent=115200`. It must write only the complete 115,200-byte frame and preserve any caller tail beyond it.
- `main.c`: local driver that builds/loads the Phase 21 diagnostic through `gamebloke::api` (`gbl_v1_create`, `gbl_v1_load_rom`, `gbl_v1_set_input`, `gbl_v1_advance`, `gbl_v1_read_video`) and validates the archived literals. This driver is local-only and may link `gamebloke::api`; the conversion function does not.
- `CMakeLists.txt`: local project; `find_package(gamebloke CONFIG REQUIRED)` or a build-tree include/link. Do not link libfuturo.
- The public API signatures are `gbl_v1_read_video(const gbl_v1_machine *machine, const gbl_v1_video *video)` and the constants `GBL_V1_VIDEO_BGR555_LE = 1`, `GBL_V1_VIDEO_BYTES = 76800`:
  ```c
  #define GBL_V1_VIDEO_BYTES UINT32_C(76800)
  ...
  GBL_V1_VIDEO_BGR555_LE = 1
  ...
  gbl_v1_status gbl_v1_read_video(const gbl_v1_machine *machine,
                                  const gbl_v1_video *video);
  ```
  `[VERIFIED: include/gamebloke/gamebloke_v1.h:20,124,233]`.
- The Phase 21 diagnostic source is present at `tests/fixtures/phase21_diagnostic.c`; the archive manifest records its build recipe and artifact digest `[VERIFIED: ls; archived fixture-manifest.json]`.

**Validation layers:**

1. **Hermetic conversion test (CI):** compile `convert.c` + a test main with owned synthetic bytes and check the exact vectors (row 1, mid-value, full extent, tail preservation, bit-15 masking). No archive, no libfuturo, no network.
2. **Local full validation:** restore the archive, build the Phase 21 diagnostic with the host compiler, run it through the API, read the frame, convert, and compare the archived BGR555/RGB24 literals and guest terminal counters. Record the result in `55-LIBFUTURO.md`.
3. **Archive preflight:** `sh scripts/check-installed-consumer.sh --archive-preflight` must print `phase21-archive: references verified` (exit 0) `[VERIFIED: temp worktree]`.

**Input-timing gap (must be documented, not fixed):** libfuturo's input model is one pending mask per advance (`LF_INPUT_AT_ADVANCE_START`); Gamebloke's is a cycle-stamped timeline. The prototype can map one mask per advance but cannot reproduce the Phase 21 cycle-1,536 timing control inside a single advance. Record this as a documented interface gap; do not file an extension request (owner gate). `[CITED: archived LIBFUTURO-FIT.md "Input timing"; STACK.md:82-138]`

**Local libfuturo checkout:** the local checkout HEAD is `34b774988d06dd1f6d94c4009da8446c03501f8d`, not the research's `3ff0daeef9fb5cb3610649dc8b07a9393e1a8c02`. It still declares `LF_VIDEO_GRAY8 = 1`, `LF_VIDEO_RGB24 = 2`, `LF_VIDEO_INDEX8 = 3` `[VERIFIED: git -C ../libfuturo rev-parse HEAD; grep ../libfuturo/include/libfuturo/libfuturo.h:49-51]`. Record the actual commit used in `55-LIBFUTURO.md`; do not repeat the stale research commit as fact.

### Pattern 4: v15.0 evidence ceiling and hermetic gate

**What:** A tracked `docs/v15.0-evidence-ceiling.md` states the exact v15.0 ceiling and non-claims; a hermetic Python gate (`tests/gates/phase55_evidence.py` + `test_phase55_evidence.py`) checks the phrases, the `agb` v16 pin, the docs overclaim audit, and the three lane records. Register it in the ci+hygiene block and both inventories.

**When to use:** HLE-30.

**Ceiling record sections (mirror `docs/v14.0-evidence-ceiling.md`):**

1. **Ceiling** — the named HLE batch under `agb-hle` v2, owned synthetic ROMs in public CI, the Phase 54 local/private replay outcome, and the three local lanes.
2. **Explicit non-claims** — the exact sentence: "There is no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation claim."
3. **Preserved evidence** — `profiles/agb.json` version 16, SHA-256 `13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`, unchanged; the v14 ceiling remains.
4. **Local lanes** — re-profile (no threshold), jsmolka counts ("passed before a named profile stop"), libfuturo prototype (RGB24, no adoption).
5. **Open owner gates** — HLE-25 owner RetroArch session (`blocking-human`), real-time target, libfuturo extension-request filing, license/publication, the Phase 54 replay commercial-title filename policy question.
6. **Scope** — no tag, release, or publication.

**Recommended exact ceiling text (the planner may tighten wording):**

> The named v15.0 HLE batch (`hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`, `agb-hle` profile v2) executes deterministically for owned synthetic ROMs in public CI. One local/private Golden Sun replay under `agb-hle` v2 was admitted by the loader and ended in a harness-level refusal (`HARNESS_FAIL`, `cpu-time-refused`) at `759,909` cycles with no recorded next stop; the run produced a valid Gamebloke capture frame at epoch 2. The Phase 55 local lanes are characterization-only: a post-fix in-game re-profile with no speed threshold, jsmolka pass counts reported as "passed before a named profile stop", and a thin BGR555LE→RGB24 libfuturo prototype with no adoption. The `agb` v16 profile and its evidence are unchanged (version 16, SHA-256 `13173b1b...d12d`). There is no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation claim. No tag, release, or publication is made.

The Phase 54 replay values are pinned in `54-REPLAY.md`:

```yaml
status: HARNESS_FAIL
stop_reason: cpu-time-refused
termination: harness-failure
next_stop_pc: not-recorded
next_stop_cycles: 759909
frame_state: valid
frame_reason: none
frame_epoch: 2
save_access: none-observed
presentation: not-observed
```
`[VERIFIED: 54-REPLAY.md:1-25]`. Do **not** say the replay advanced to a next stop or produced a visible session. HLE-25 remains open; `54-OWNER-SESSION.md` opens with `status: blocking-human` `[VERIFIED: 54-OWNER-SESSION.md:1-20]`.

**Gate structure (reuse, do not duplicate):**

`tests/gates/phase49_evidence.py` already implements the overclaim machinery: `normalize`, `_sentence_overclaims`, `check_docs`, and `FORBIDDEN_OVERCLAIMS` (assertive verb forms, negation-aware) `[VERIFIED: tests/gates/phase49_evidence.py:68-153]`. The v15 gate should import those helpers (as `phase43_profile.py` imports `phase41_measure.py`) and implement its own `check_record` / `check_profile` / `check_lane_records`. Do not modify the v14 gate.

**Required phrases to check (suggested; the planner finalizes):**

- `hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`
- `agb-hle` and `v2` (or `profile v2`)
- `owned synthetic ROMs`
- `HARNESS_FAIL` and `cpu-time-refused` and `759,909`
- `no recorded next stop` (or `next stop` plus `not-recorded`)
- `valid` frame and `epoch 2`
- `no speed threshold`
- `passed before a named profile stop`
- `BGR555LE` and `RGB24` and `115,200` (or `115200`) and `720`
- `no link` / `no vendored header` / `no GBA profile` / `no extension-request filing` (or `no adoption`)
- `profiles/agb.json` and `version 16` and `unchanged`
- `no Nintendo BIOS equivalence` and `compatibility` and `accuracy` and `playability` and `real-time behavior` and `presentation`
- `no tag` / `no release` / `no publication`
- `blocking-human` (HLE-25)

Keep the list focused; too many phrases makes the record brittle. The negative controls in `test_phase55_evidence.py` must prove each missing phrase and each overclaim form fails.

**Profile pin:** `EXPECTED_PROFILE_VERSION = 16`, `EXPECTED_PROFILE_SHA256 = "13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d"`, `EXPECTED_PROFILE_ID = "agb"`, `EXPECTED_PROFILE_SCHEMA = "gamebloke.profile/1"` `[VERIFIED: tests/gates/phase49_evidence.py:33-38; shasum]`. The file itself opens with:

```json
{
  "schema": "gamebloke.profile/1",
  "profile_version": 16,
  "id": "agb",
```
`[VERIFIED: profiles/agb.json:1-4]`. The v15 gate can reuse the v14 constants or import them.

**Docs audit:** include `docs/evidence-contract.md`, `docs/profile-agb-hle.md`, `docs/verification.md`, `docs/verify.md`, `docs/jsmolka-source-audit.md`, and the new lane records. All currently pass `phase49_evidence.check_docs` with zero findings `[VERIFIED: python3 run of check_docs on those docs]`. Add the v15 ceiling cross-link next to the existing v14 link in `docs/evidence-contract.md:490-491` and `docs/profile-agb-hle.md:92`.

### Pattern 5: Close-out record and state updates

**What:** Write `55-CLOSE-OUT.md` (mirroring `49-CLOSE-OUT.md`), update the workstream `REQUIREMENTS.md`/`ROADMAP.md`/`STATE.md`, and leave the milestone audit to `/gsd-audit-milestone`.

**When to use:** HLE-30 close-out.

**Precedent (read this session):**

- `49-CLOSE-OUT.md` frontmatter: `schema: gamebloke.phase49-close-out/1`, `phase`, `date`, `branch`, `commit`, `ci_commit`, `hygiene_commit`, `diagnostics_commit`, `ci`, `hygiene`, `diagnostics`, `agb_profile_version`, `agb_profile_sha256`, `tags: none`, `releases: none`, `owner_gates` `[VERIFIED: 49-CLOSE-OUT.md:1-18]`.
- Body sections: CI workflow, Hygiene workflow, Diagnostics workflow, Tag and release state, Preserved `agb` v16 evidence, Open owner gates `[VERIFIED: 49-CLOSE-OUT.md:20-89]`.
- The v14 milestone audit was a separate `v14.0-MILESTONE-AUDIT.md`; Phase 49 did not create it. Phase 55 should leave the audit to the milestone command and record the milestone as ready for audit `[VERIFIED: v14.0-MILESTONE-AUDIT.md:1-38]`.

**Close-out checks to record:**

- `cmake --workflow --preset ci` (includes the new `gates.phase55.evidence.unit` and `libfuturo.rgb24`).
- `cmake --workflow --preset hygiene` (includes the new record gate via the `records` label).
- `cmake --workflow --preset diagnostics` only if the pinned toolchain is present; if not, record the explicit `SKIPPED: arm-toolchain-absent` and do not call it a pass. The v14 close-out recorded diagnostics as a pass because the toolchain receipt was present `[VERIFIED: 49-CLOSE-OUT.md:42-65]`. This host currently has `toolchain: install-missing` `[VERIFIED: sh scripts/fetch-toolchain.sh --check --root build/toolchains]`; install it before claiming a diagnostics pass, or record the absence.
- `git tag --list 'v15*'` → empty; `git ls-remote --tags origin 'v15*'` → empty; `gh release view v15.0` → non-zero; `gh release list` → no v15 row. No tag/release/publication.
- `git diff <v15-start>..HEAD -- profiles/agb.json` empty and `shasum -a 256 profiles/agb.json` = the v16 pin.
- `sh scripts/check-installed-consumer.sh --archive-preflight` → `phase21-archive: references verified`.
- The Phase 54 replay record is referenced, not modified; its commercial-title filename is recorded as an open policy question.

**State updates:**

- `REQUIREMENTS.md`: HLE-27, HLE-28, HLE-29, HLE-30 → Complete; HLE-25 stays Pending (`blocking-human`); traceability table updated.
- `ROADMAP.md`: Phase 55 checkbox and plan row; keep the v15 milestone status honest (the milestone is not fully closed while HLE-25 is open).
- `STATE.md`: current phase 55, status/stopped-at/last-activity, progress counts, deferred verification table (Phase 54 remains `verification_deferred_human` until `/gsd-verify-work 54` passes), and the operator next steps (owner HLE-25 session, real-time target, libfuturo filing, license/publication).
- Do not mark the milestone complete or create `v15.0-MILESTONE-AUDIT.md`; that is the milestone-audit command's job.

### Pattern 6: Local-vs-CI boundary and record-gate registration

**What:** Keep the three lanes local-only; put only hermetic record/behavior checks in CI. Register new gates in the ci+hygiene block and both inventories.

**When to use:** Every new gate/record.

**Registration mechanics (read this session):**

- The ci+hygiene block in `tests/ci_gates.cmake` currently holds the Phase 45, 48, 49, 54 record gates; each is `gbl_add_test(NAME gates.phaseXX....unit LABELS gate records unit COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phaseXX_...)` with `TIMEOUT 60` `[VERIFIED: tests/ci_gates.cmake:37-96]`.
- The ci-only Python gate block holds the phase37/41/43/44 unit tests `[VERIFIED: tests/ci_gates.cmake:266-293]`.
- Inventory rows are sorted and exact: `gates.phase41.measure.unit gate,unit`, `gates.phase43.profile.unit gate,unit`, `gates.phase49.evidence.unit gate,records,unit`, `gates.phase54.replay.unit gate,records,unit` in `tests/inventory/ci.txt:982-990`; `gates.phase49.evidence.unit gate,records,unit`, `gates.phase54.replay.unit gate,records,unit` in `tests/inventory/hygiene.txt:49-51` `[VERIFIED: tests/inventory/ci.txt:982-990; tests/inventory/hygiene.txt:49-51]`.
- `gbl_inventory_compare` fails configure with `inventory: configure-mismatch` when registration and the sorted inventory differ `[VERIFIED: cmake/GblTests.cmake:66; cmake/InventoryCompare.cmake:21-57]`.
- The hygiene preset selects by the `records` label; a record gate without `records` is registered but not run in hygiene.

**What a new lane record/gate needs:**

- A Python module + `unittest` test under `tests/gates/`.
- A `gbl_add_test` registration in the ci+hygiene block (record gate) or the ci-only block (behavior gate).
- Sorted rows in `tests/inventory/ci.txt` and, for record gates, `tests/inventory/hygiene.txt`.
- Labels: `gate records unit` for a record gate; `gate unit` for a behavior gate; add `hle`/`libfuturo` only if the existing convention needs it.
- A 60 s timeout and at least one negative control per rule (missing phrase, overclaim, wrong pin, wrong count, full-suite claim, adoption claim).
- No private evidence, no ROM execution, no network, no Docker.

**Local lanes stay out of CI:** the re-profile refuses `private-evidence-missing`; the jsmolka script refuses `public-ci-refused`; the libfuturo full validation needs the archive and the local diagnostic. CI only checks the tracked records and the owned-synthetic conversion.

### Anti-Patterns to Avoid

- **Calling the jsmolka stops a suite failure or a full-suite pass.** The ARM/Thumb stops are deliberate profile-policy stops; report "passed before a named profile stop" and the exact counts.
- **Adding a speed threshold or a cross-workload delta.** The re-profile is characterization-only; no pass/fail, no regression bar, no "faster than" claim.
- **Restoring the archive at `a72dd49c`.** It fails the current preflight; use the `gsd/v4.0-audio` tip (`614d1c10`) or another commit whose manifest has the `milestones/v5.0-phases` notice path.
- **Linking libfuturo, vendoring the header, adding a GBA profile, or filing an extension request.** The prototype is a conversion proof only.
- **Committing ROM/BIOS/save bytes, private paths, or 64-hex digests.** Tracked records carry sanitized fields only.
- **Claiming the Phase 54 replay advanced or produced a visible session.** It ended `HARNESS_FAIL`/`cpu-time-refused` at 759,909 cycles with no next stop; HLE-25 is open.
- **Marking HLE-25 or the milestone complete.** The owner session remains `blocking-human`.
- **Creating a tag, release, package, or publication.** None is authorized.
- **A gate-only plan.** Every new gate needs a behavior/record target and a negative control; the libfuturo conversion test is the behavior test.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| In-game throughput measurement | A new benchmark harness or framework | `tests/gates/phase41_measure.py` | Existing ABBA pairs, guest-work equality, witness cross-check, pinned ceiling. |
| Host-time profile | A new profiler or `-pg` build | `tests/gates/phase43_profile.py capture` + macOS `sample(1)` | Existing 1 ms exclusive sampling, identity binding, receipt validation. |
| jsmolka suite execution | A new parser/framework or devkitARM rebuild | `scripts/run-local-cpu-suites.sh` + `tests/gates/jsmolka_case.cmake` | Pinned ROMs, derived direct-start variants, source binding, hosted-CI refusal. |
| jsmolka pass-count derivation | Ad-hoc hard-coded numbers | A tracked source-bound table + record gate | The counts must bind to the revision, source paths/digests, and stop tests. |
| BGR555LE→RGB24 conversion | A new conversion library | The same `expand5` as `adapters/libretro/gamebloke_libretro.c` | One conversion policy; the literals validate it. |
| Phase 21 archive validation | A new manifest parser | `sh scripts/check-installed-consumer.sh --archive-preflight` | It already validates the manifest/notice/README/reference containment. |
| Evidence ceiling checks | A new regex engine | `tests/gates/phase49_evidence.py` overclaim helpers | Negation-aware assertive-form matching is already implemented and tested. |
| Record-gate structure | A new test framework | The `phase48`/`phase54` Python record-gate pattern | Hermetic, ci+hygiene, inventory-friendly, negative controls. |
| Toolchain install | A manual toolchain build | `sh scripts/fetch-toolchain.sh --root build/toolchains` | Pinned lock, digest verification, host detection. |

**Key insight:** every lane already has a working harness; Phase 55's work is binding, reporting, and gating, not reimplementing measurement or conversion.

## Runtime State Inventory

Not applicable — this is not a rename/refactor/migration phase. No stored data, live service config, OS-registered state, secrets/env vars, or build artifacts embed a renamed string. The only stateful changes are tracked planning/docs files and the ignored local evidence trees (`private/phase41-measurement`, `private/phase43-profile`, `build/`), which are additive.

## Common Pitfalls

### Pitfall 1: Restoring the wrong Phase 21 archive commit (MP-13)
**What goes wrong:** The plan restores `a72dd49c` because the CONTEXT names it, then `--archive-preflight` fails with `invalid notice reference` and the libfuturo lane blocks.
**Why it happens:** `a72dd49c`'s manifest still points at `.planning/phases/...`; the current preflight expects `.planning/milestones/v5.0-phases/...`.
**How to avoid:** Restore the `gsd/v4.0-audio` tip (`614d1c10`, manifest `ffddc868...`) and run the preflight before any prototype work.
**Warning signs:** `phase21-archive: notice unavailable` or `invalid notice reference`; a manifest digest other than `ffddc868...`.

### Pitfall 2: Missing pinned ARM toolchain blocks the re-profile (MP-11)
**What goes wrong:** `phase41_measure.py measure` fails with `driver-missing` because `build/diagnostics-arm` cannot be built without the pinned toolchain.
**Why it happens:** The toolchain is not installed on this host (`toolchain: install-missing`); the re-profile builds `rkanoid_measure`/`rkanoid_witness` with it.
**How to avoid:** Run `sh scripts/fetch-toolchain.sh --root build/toolchains` first, then `cmake --preset diagnostics-arm` and build the two targets. If the toolchain cannot be installed, record the lane as blocked and do not invent numbers.
**Warning signs:** `toolchain: install-missing`; `driver-missing`; no `build/diagnostics-arm/CMakeCache.txt`.

### Pitfall 3: The 59.737 Hz number treated as exact (MP-11)
**What goes wrong:** The record computes a ratio against 59.737 and presents it as the exact cadence.
**Why it happens:** GBATEK prints 59.737 Hz; the repository's own arithmetic gives `16,777,216 / 280,896 = 59.7275... Hz`.
**How to avoid:** Report the exact derived 59.7275 Hz and label 59.737 as the nominal GBATEK value. Do not invent a third number.
**Warning signs:** A record that says "exact 59.737" or a ratio with more precision than the measurement supports.

### Pitfall 4: jsmolka overclaim (MP-12)
**What goes wrong:** The record says "the suite passes" or "ARM/Thumb pass" because the lane exited or because the stop is a profile policy.
**Why it happens:** The suites write a failure number to R12/R7; the ARM/Thumb stops are deliberate profile-policy stops, not clean passes.
**How to avoid:** Report "passed before a named profile stop" with the exact counts (ARM 91 before test 234; Thumb 102 before test 227; memory 13/13) and state "not a full-suite pass".
**Warning signs:** The words "full suite", "clean pass", "all tests pass" for ARM/Thumb; no stop number; a count without a source-bound table.

### Pitfall 5: Re-profile overclaim or stale binding (MP-11)
**What goes wrong:** The record compares the new rate to the old rate as a speedup, mixes the short phase41 window with the long phase43 window, or cites a receipt whose driver/script digest changed.
**Why it happens:** The two harnesses use different windows (epoch 10 vs epoch 190); the receipt is bound to the driver and script digests.
**How to avoid:** Report each number with its window; no delta; re-measure after a rebuild or script edit; validate with `--require-files`; keep the raw receipts private.
**Warning signs:** `stale-driver`; a rate without a window; a "faster/slower" claim; a cross-workload comparison.

### Pitfall 6: libfuturo format/stride/order/tail bug (MP-13)
**What goes wrong:** The prototype passes a 480-byte BGR555 stride as RGB24, swaps R/B, ignores bit 15, uses a different 5-to-8 expansion, writes past 115,200, or claims a libfuturo GBA profile.
**Why it happens:** The source frame is 240×160×2 bytes; the target is 240×160×3 bytes; libfuturo has no GBA profile.
**How to avoid:** Use `expand5 = (c << 3) | (c >> 2)`, R/G/B order, stride 720, extent 115,200, preserve the tail, mask bit 15, and validate the archived literals. Keep the header external; do not link or vendor.
**Warning signs:** A 76,800-byte RGB24 output; `ff 00 00` where `00 00 ff` is expected; a tail byte changed; a libfuturo dependency or GBA profile in the diff.

### Pitfall 7: Phase 54 replay outcome laundering (CP-12)
**What goes wrong:** The close-out says the replay "advanced past the IRQ stop" or "produced a visible session" because a valid frame was captured.
**Why it happens:** `54-REPLAY.md` records `HARNESS_FAIL`/`cpu-time-refused` at 759,909 cycles, no next stop, frame valid epoch 2; a valid capture is not presentation.
**How to avoid:** State the exact replay values and separate loader admission, next stop, frame validity, save access, and presentation. Keep HLE-25 `blocking-human`.
**Warning signs:** "advanced", "next stop", "visible session", "presentation" without the no-claim sentence; HLE-25 marked complete.

### Pitfall 8: HLE-25 / presentation overclaim
**What goes wrong:** The close-out claims the owner session ran or that presentation/playability/real-time is established.
**Why it happens:** HLE-25 is still open; `54-OWNER-SESSION.md` is a `blocking-human` template.
**How to avoid:** Record HLE-25 as open, `blocking-human`; no presentation/playability/real-time claim. The v15 ceiling says the owner session is deferred/open.
**Warning signs:** `presentation: observed`; "playable"; "real-time"; HLE-25 Complete.

### Pitfall 9: The Phase 54 commercial-title filename policy
**What goes wrong:** The close-out silently accepts or silently removes `rom_file: Golden Sun (USA, Europe).gba` from `54-REPLAY.md`.
**Why it happens:** The tracked replay record names the commercial title; the context asks for it to be recorded as an open policy question, and the Phase 54 gate pins the exact filename.
**How to avoid:** Record it as an explicit open policy question in `55-CLOSE-OUT.md`; do not modify the Phase 54 record (the phase 54 gate pins the value). No ROM bytes, digest, or private path is committed.
**Warning signs:** A modified `54-REPLAY.md`; a close-out that ignores the filename; a digest or private path in the record.

### Pitfall 10: Inventory/gate registration mismatch
**What goes wrong:** A new gate is registered but not listed (or listed but not registered), so configure fails with `inventory: configure-mismatch`; or a record gate lacks the `records` label and never runs in hygiene.
**Why it happens:** `gbl_inventory_compare` requires exact sorted rows; the hygiene preset selects by label.
**How to avoid:** Add the sorted row to both inventories; use `gate records unit`; run `cmake --preset ci` and `cmake --workflow --preset hygiene`.
**Warning signs:** `inventory: configure-mismatch`; `inventory: skipped-not-allowed`; the gate absent from the hygiene JUnit.

### Pitfall 11: Private evidence or rights-bearing content in tracked records
**What goes wrong:** The re-profile/jsmolka/libfuturo records include a private path, a ROM digest, a commercial filename beyond the existing Phase 54 record, or bytes.
**Why it happens:** The raw receipts and ROMs are local-only; the tracked record is public.
**How to avoid:** Track sanitized fields only; the record gate scans for `/private/`, home paths, 64-hex digests, BIOS/save filenames, and owner-roms paths (reuse the phase54 forbidden-pattern approach).
**Warning signs:** A 64-hex digest in a tracked record; `/Users/`; `gba_bios.bin`; `.sav`; `owner-roms`.

### Pitfall 12: Gate-only plan
**What goes wrong:** The plan adds record gates but no behavior/record target, so it proves only that prose matches prose.
**Why it happens:** The phase is docs-heavy; it is tempting to skip the actual lane runs.
**How to avoid:** Each lane has a real local run and a receipt; the libfuturo conversion has an owned-synthetic behavior test. The record gate is an additional check, not the deliverable.
**Warning signs:** No local command in the plan; no receipt/run directory; no conversion test.

## Code Examples

### 1. Post-fix re-profile commands

```sh
sh scripts/fetch-toolchain.sh --root build/toolchains
cmake --preset diagnostics-arm
cmake --build --preset diagnostics-arm --target rkanoid_measure rkanoid_witness
python3 -B tests/gates/phase41_measure.py measure
python3 -B tests/gates/phase41_measure.py validate --kind measurement \
  --receipt private/phase41-measurement/evidence/RUN/measurement.json --require-files
python3 -B tests/gates/phase43_profile.py capture --captures 3
python3 -B tests/gates/phase43_profile.py validate-receipt --receipt RECEIPT --require-files
```

### 2. Re-profile record skeleton (`55-REPROFILE.md`)

```markdown
---
schema: gamebloke.phase55-reprofile/1
phase: 55
status: measured
fixture: private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin
fixture_sha256: b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48
build_commit: <40-hex HEAD>
build_type: Release
driver_sha256: <from receipt>
driver_macho_uuid: <from receipt>
task_driver_sha256: <from receipt>
profile: agb/direct-start/none/rom-only
window: <phase41 short window or phase43 long window>
guest_work:
  image_sha256: <from receipt>
  events_sha256: <from receipt>
  epoch_reached: <from receipt>
  final_cycles: <from receipt>
  retired_instructions: <from receipt>
  frame_sha256: <from receipt>
  ram_sha256: <from receipt>
measured_rate:
  guest_fps_median: <from receipt>
  realtime_ratio_median: <from receipt>
  comparison_hz: "59.7275 exact (16,777,216 / 280,896); 59.737 nominal GBATEK"
threshold: none
verdict: characterization-only
receipt: private/phase41-measurement/evidence/RUN/measurement.json
---

# Post-fix in-game re-profile

This is a dated, one-host characterization of the named fixture/build/profile.
There is no speed threshold, no pass/fail, and no delta across workloads.
The raw receipt and profile captures stay in ignored `private/`; only sanitized
fields are transcribed here. The Phase 43 `compare` result (`improvement-verified`)
is prior same-workload evidence; this re-profile does not compute a new speedup.
```

### 3. jsmolka pass-count table (`docs/jsmolka-source-audit.md` addition)

```markdown
## Pass counts at the pinned revision

The counts below are bound to revision
`a7113b67e63f83a9b321696ddd7042ccfad6c881` and the stop tests/opcodes in the
"Compatibility stops" section. They are "passed before a named profile stop",
not a full-suite pass.

| Suite | Test labels | Named profile stop | Passed before the stop | Not run after the stop |
|---|---:|---|---:|---:|
| ARM | 183 | test 234, `0xE15FF000` (`CMP` Rd=PC) | 91 | 143 |
| Thumb | 109 | test 227, `0xC800` (empty `LDM`) | 102 | 7 |
| Memory | 13 | none; result register zero | 13 | 0 |

This lane is local-only and is not a CI gate. It makes no compatibility,
hardware-accuracy, or playability claim. A named profile stop is a deliberate
policy stop, not a suite failure.
```

### 4. libfuturo conversion function and test vectors

```c
/* examples/libfuturo-adapter/convert.c */
#include "convert.h"

static uint8_t expand5(uint16_t component)
{
    return (uint8_t)((component << 3u) | (component >> 2u));
}

void gbl_rgb24_from_bgr555(const uint8_t *src, size_t src_bytes,
                           uint8_t *dst, size_t dst_capacity,
                           size_t *dst_extent)
{
    size_t pixel;
    if (src_bytes < GBL_BGR555_BYTES || dst_capacity < GBL_RGB24_BYTES) {
        *dst_extent = 0u;
        return;
    }
    for (pixel = 0u; pixel < GBL_RGB24_PIXELS; ++pixel) {
        const uint16_t v = (uint16_t)(src[pixel * 2u] |
                                      ((uint16_t)src[pixel * 2u + 1u] << 8u));
        dst[pixel * 3u + 0u] = expand5((uint16_t)(v & 31u));        /* R */
        dst[pixel * 3u + 1u] = expand5((uint16_t)((v >> 5u) & 31u)); /* G */
        dst[pixel * 3u + 2u] = expand5((uint16_t)((v >> 10u) & 31u));/* B */
    }
    *dst_extent = GBL_RGB24_BYTES;
}
```

Test vectors (owned synthetic bytes):

```text
BGR555 0x001f -> RGB24 ff 00 00
BGR555 0x03e0 -> RGB24 00 ff 00
BGR555 0x0000 -> RGB24 00 00 00
BGR555 0x0010 -> RGB24 84 00 00
row 1 at byte 720 = ff 00 00 00 ff 00 00 00 00
full extent = 115200, stride = 720
tail byte at offset 115200 (if capacity allows) is unchanged
```

### 5. Archive restore and preflight

```sh
git checkout gsd/v4.0-audio -- \
  .planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit
sh scripts/check-installed-consumer.sh --archive-preflight
# expected: phase21-archive: references verified
```

### 6. Evidence gate skeleton (reuse the phase49 overclaim helpers)

```python
import phase49_evidence as overclaim

REQUIRED_PHRASES = (
    "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq",
    "agb-hle",
    "owned synthetic ROMs",
    "HARNESS_FAIL",
    "cpu-time-refused",
    "759,909",
    "no speed threshold",
    "passed before a named profile stop",
    "BGR555LE",
    "RGB24",
    "115,200",
    "no Nintendo BIOS equivalence",
    "compatibility",
    "accuracy",
    "playability",
    "real-time behavior",
    "presentation",
    "profiles/agb.json",
    "version 16",
    "unchanged",
    "no tag",
    "no release",
    "blocking-human",
)

def check_record(text):
    flat = overclaim.normalize(text)
    findings = [f"missing phrase {p!r}" for p in REQUIRED_PHRASES if p not in flat]
    for sentence in overclaim.SENTENCE_RE.split(flat):
        for label in overclaim._sentence_overclaims(sentence):
            findings.append(f"assertive overclaim: {label}")
    return findings
```

### 7. Close-out record skeleton (`55-CLOSE-OUT.md`)

```markdown
---
schema: gamebloke.phase55-close-out/1
phase: 55
date: <date>
branch: <branch>
commit: <commit>
ci: pass
hygiene: pass
diagnostics: pass|skipped-arm-toolchain-absent
agb_profile_version: 16
agb_profile_sha256: 13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d
tags: none
releases: none
owner_gates: HLE-25 owner RetroArch session; real-time target; libfuturo filing; license/publication
---

# Phase 55 Close-out Record

## CI workflow
## Hygiene workflow
## Diagnostics workflow
## Tag and release state
## Preserved `agb` v16 evidence
## Local lanes
## Open owner gates
## Phase 54 replay filename policy (open question)
## Scope
```

### 8. Registration and inventory snippets

```cmake
# tests/ci_gates.cmake (ci+hygiene block)
gbl_add_test(
  NAME gates.phase55.evidence.unit
  LABELS gate records unit
  COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase55_evidence
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
set_tests_properties(gates.phase55.evidence.unit PROPERTIES TIMEOUT 60)
```

```text
# tests/inventory/ci.txt (sorted)
gates.phase55.evidence.unit gate,records,unit
libfuturo.rgb24 gate,unit

# tests/inventory/hygiene.txt (sorted)
gates.phase55.evidence.unit gate,records,unit
```

The exact names are the planner's choice; keep them sorted and registered.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Suite score / "passes" | "Passed before a named profile stop" with source-bound counts | Phase 55 | Honest about deliberate profile stops; no compatibility overclaim. |
| Ad-hoc performance numbers | Dated, one-host, fixture/build/profile-bound receipt with no threshold | Phase 41/43, refreshed Phase 55 | Characterization, not a gate. |
| BGR555 passed as RGB24 or a new conversion library | Same `expand5`, R/G/B, stride 720, extent 115,200 | Phase 55 | One conversion policy; literals validate it. |
| Archive restore at a stale commit | Restore the branch tip with the current notice path | Phase 55 | `--archive-preflight` passes; no invented fix. |
| Evidence claims in prose only | Hermetic ceiling gate with overclaim regexes and profile pin | Phase 49/55 | Missing/overclaiming prose fails CI/hygiene. |
| Milestone audit by the phase | Phase close-out record + separate `/gsd-audit-milestone` | v14 precedent | The audit remains independent. |

**Deprecated/outdated:**

- `a72dd49c` as the Phase 21 archive restore commit: its manifest notice path is stale; use the branch tip.
- The research's libfuturo HEAD `3ff0dae...`: the local checkout is `34b77498...`; record the actual commit.
- The pre-fix `~0.10-0.13x` numbers: refresh them with the post-fix receipt; do not present them as the current rate.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The jsmolka counts (ARM 91/234, Thumb 102/227, memory 13/13) are research-derived at the pinned revision and have not been re-derived this session. | Pattern 2 | A wrong count would be a factual error; the plan must bind the table to the pinned source and re-derive/validate before publishing. |
| A2 | The post-fix measured rate and leaves are unknown until the lane runs. | Pattern 1 | Any guessed number is invalid; the plan must measure and pin after observation. |
| A3 | The pinned ARM toolchain can be installed with `sh scripts/fetch-toolchain.sh --root build/toolchains` (network). | Environment | If the network/toolchain is unavailable, HLE-27 is blocked; record the block, do not invent numbers. |
| A4 | The `gsd/v4.0-audio` tip `614d1c10` is the correct archive restore source; `a72dd49c` is stale. | Pattern 3 | A wrong restore fails the preflight; use the tip and verify. |
| A5 | The local libfuturo checkout HEAD `34b77498...` is the reference used; the research commit `3ff0dae...` is stale. | Pattern 3 | A wrong commit in the record is a provenance error; record the actual HEAD and re-read the header. |
| A6 | HLE-25 remains open `blocking-human`; the owner session did not run. | Close-out | Claiming it would be a false presentation/playability claim. |
| A7 | The Phase 54 replay commercial-title filename policy is unresolved. | Close-out | Silently accepting/removing it would pre-empt an owner policy decision. |
| A8 | `docs/verification.md` is the only tracked place for measured numbers (per its own convention). | Pattern 1 | Putting numbers only in the ceiling record would break the established convention. |
| A9 | The v15 milestone audit is a separate `/gsd-audit-milestone` step, not a Phase 55 artifact. | Pattern 5 | Creating it in Phase 55 would duplicate/conflict with the audit command. |

## Open Questions (RESOLVED)

1. **Which commit should the Phase 21 archive restore use?**
   - What we know: the CONTEXT says `a72dd49c`; the current preflight rejects its manifest notice path; the branch tip `614d1c10` passes.
   - Resolution: **use the branch tip** (`gsd/v4.0-audio` at `614d1c10`, manifest `ffddc868...`) and verify with `--archive-preflight`. If the owner wants the exact `a72dd49c` tree, the notice path in the restored manifest must be updated (a data migration) and the preflight re-run; the tip is simpler and verified.

2. **How should the re-profile report "against 59.737 Hz"?**
   - What we know: the requirement says 59.737; the exact derived value is 59.7275; the repo already labels 59.737 as inexact.
   - Resolution: report the exact 59.7275 and name 59.737 as the nominal GBATEK value; no third number.

3. **How should the jsmolka counts be derived?**
   - What we know: the counts are research-derived; the source is not tracked; the stop tests/opcodes are in the audit.
   - Resolution: add a tracked source-bound table to `docs/jsmolka-source-audit.md` (revision + source paths/digests + stop tests/opcodes + counts), and have the lane report the observed stop names/counts from that table. Optionally re-fetch the pinned source and re-derive the counts in a local script; do not hard-code unbound numbers.

4. **Where should the lane records live?**
   - What we know: the context leaves filenames to discretion; the phase 48/54 convention is a tracked record in the phase directory plus a hermetic gate.
   - Resolution: `55-REPROFILE.md`, `55-JSMOLKA.md`, `55-LIBFUTURO.md`, `55-CLOSE-OUT.md` under the phase directory; one `gates.phase55.evidence.unit` checks all three lane records + the ceiling; `docs/verification.md`/`docs/jsmolka-source-audit.md` carry the public summaries.

5. **Should the libfuturo prototype be committed?**
   - What we know: the research recommends `examples/libfuturo-adapter/` or `adapters/libfuturo/`; the prototype is local-only and must not link/vendor libfuturo.
   - Resolution: commit the pure conversion function + a local driver under `examples/libfuturo-adapter/`; keep the full archive-based validation local. The conversion test uses owned synthetic bytes and runs in CI; the driver is not a CI test.

6. **Does the v15 close-out create the milestone audit?**
   - What we know: Phase 49 wrote `49-CLOSE-OUT.md`; the v14 audit was a separate `v14.0-MILESTONE-AUDIT.md`.
   - Resolution: no; write the close-out record and state updates, leave the audit to `/gsd-audit-milestone`.

7. **What exactly should the close-out say about the Phase 54 replay?**
   - What we know: `54-REPLAY.md` pins `HARNESS_FAIL`/`cpu-time-refused` at `759,909`, no next stop, frame valid epoch 2; `54-OWNER-SESSION.md` is `blocking-human`.
   - Resolution: state those exact values, separate the observations, and make no compatibility/accuracy/playability/presentation claim. HLE-25 remains open.

8. **What is the libfuturo commit to record?**
   - What we know: the research says `3ff0dae...`; the local checkout is `34b77498...`; `LF_VIDEO_RGB24 = 2` is present.
   - Resolution: record the actual checkout HEAD used and re-read the header; do not repeat the stale research commit as fact.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CMake | Build/gates | ✓ | 4.4.3 (min 3.25) | — |
| Ninja | Build | ✓ | 1.13.2 | Makefiles |
| C17 host compiler | Prototype/conversion test | ✓ | Apple clang 21.0.0 | — |
| Python | Record gates | ✓ | 3.15.2 (min 3.8) | — |
| macOS `sample(1)` | Phase 43 capture | ✓ | `/usr/bin/sample` | — |
| Pinned ARM toolchain 15.2.1-1.1 | `diagnostics-arm` driver build (phase41/43) | ✗ | `toolchain: install-missing` | `sh scripts/fetch-toolchain.sh --root build/toolchains` (network); or defer HLE-27 with the block recorded |
| Private fixture `rkanoid-fast-smoke.bin` | Phase 41/43 | ✓ | SHA-256 `b04e9232...` | — |
| Docker | Optional container lanes | ✓ | 29.5.2 | Not needed for this phase |
| libfuturo checkout | Read-only header reference | ✓ | HEAD `34b77498...` | Any equivalent local checkout; record the actual HEAD |
| Phase 21 archive | libfuturo literals | ✗ | absent | Restore from `gsd/v4.0-audio` tip `614d1c10`; `--archive-preflight` |
| jsmolka ROMs | Local lane | ✓ | `.fixtures/jsmolka/{arm,thumb,memory}.gba` | `--fetch` if missing |
| jsmolka source | Count re-derivation | ✗ | not tracked | Tracked source-bound table from the audit; optional pinned fetch |
| `gh` CLI | No-release check | assumed ✓ | host CLI | Verify auth; if unavailable, record the check as not run and do not claim a release check |

**Missing dependencies with no fallback:**

- The pinned ARM toolchain is required to build the phase41/43 driver on this host. Install it (network) or record HLE-27 as blocked; do not fabricate a measurement.
- HLE-25's permitted owner host is a human gate, not a build dependency; it remains open.

**Missing dependencies with fallback:**

- Phase 21 archive → restore from the branch tip.
- jsmolka source → use the tracked source-bound table; optionally fetch the pinned source for re-derivation.
- libfuturo header commit → use the local checkout and record the actual HEAD.

## Validation Architecture

> `workflow.nyquist_validation` is `true` in `.planning/config.json`; this section is required.

### Test Framework

| Property | Value |
|----------|-------|
| Framework | CTest + CMake `-P` gate scripts; Python `unittest` for record gates; host C compiler for the conversion test |
| Config file | `CMakePresets.json` (`ci` preset; `tests/inventory/ci.txt`) |
| Quick run command | `ctest --test-dir build/ci -R '^(gates\.phase55\.|libfuturo\.rgb24)' --output-on-failure` |
| Full suite command | `cmake --workflow --preset ci` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|--------------|
| HLE-27 | Re-profile record states the exact fixture/build/profile/counters, the measured rate, no threshold, no cross-workload delta | unit (hermetic record gate) | `ctest --test-dir build/ci -R '^gates\.phase55\.evidence\.unit$'` | ❌ Wave 0 |
| HLE-27 | The private receipt is internally consistent and all retained files are present | local validation | `python3 -B tests/gates/phase41_measure.py validate --kind measurement --receipt RECEIPT --require-files` | ✅ harness exists; new run |
| HLE-28 | jsmolka record states the source-bound table and "passed before a named profile stop", not a full-suite pass | unit (hermetic record gate) | `ctest --test-dir build/ci -R '^gates\.phase55\.evidence\.unit$'` | ❌ Wave 0 |
| HLE-28 | The local lane runs the three suites and reports the stops | local only | `sh scripts/run-local-cpu-suites.sh --fetch --build-dir build/ci` | ✅ lane exists |
| HLE-29 | BGR555LE→RGB24 conversion: `expand5`, R/G/B, stride 720, extent 115,200, tail preserved, bit 15 masked | unit (owned synthetic behavior) | `ctest --test-dir build/ci -R '^libfuturo\.rgb24$'` | ❌ Wave 0 |
| HLE-29 | Full validation against the archived Phase 21 literals | local only | build/run `examples/libfuturo-adapter/main`; `sh scripts/check-installed-consumer.sh --archive-preflight` | ✅ archive restore + new driver |
| HLE-30 | Ceiling record states the exact ceiling, non-claims, `agb` v16 pin, and lane boundaries | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase55\.evidence\.unit$'` | ❌ Wave 0 |
| HLE-30 | Docs audit has no assertive overclaim | unit (hermetic) | same gate; `python3 -B tests/gates/phase55_evidence.py --docs ...` | ❌ Wave 0 |
| HLE-30 | No tag/release/publication; v16 profile unchanged | close-out check | `git tag --list 'v15*'`; `git ls-remote --tags origin 'v15*'`; `gh release view v15.0`; `shasum -a 256 profiles/agb.json` | ✅ commands exist |

### Sampling Rate

- **Per task commit:** `cmake --preset ci && ctest --test-dir build/ci -R '^(gates\.phase55\.|libfuturo\.rgb24)' --output-on-failure`
- **Per wave merge:** `cmake --workflow --preset ci` (and `cmake --workflow --preset hygiene` for the record gate)
- **Phase gate:** Full ci and hygiene green; the three local lanes run and their receipts validate; the archive preflight passes; HLE-25 remains `blocking-human`.

### Wave 0 Gaps

- [ ] `docs/v15.0-evidence-ceiling.md` — the exact ceiling and non-claims
- [ ] `tests/gates/phase55_evidence.py` + `test_phase55_evidence.py` — record gate + negative controls
- [ ] `tests/gates/libfuturo_rgb24.cmake` + `libfuturo_rgb24_test.c` — owned-synthetic conversion behavior test
- [ ] `examples/libfuturo-adapter/{convert.c,convert.h,main.c,CMakeLists.txt}` — thin prototype + local driver
- [ ] `55-REPROFILE.md`, `55-JSMOLKA.md`, `55-LIBFUTURO.md`, `55-CLOSE-OUT.md`
- [ ] `docs/verification.md` — post-fix re-profile, jsmolka counts, libfuturo section
- [ ] `docs/verify.md` — lane table/commands update
- [ ] `docs/jsmolka-source-audit.md` — source-bound pass-count table
- [ ] `docs/evidence-contract.md`, `docs/profile-agb-hle.md` — v15 ceiling cross-link
- [ ] `tests/ci_gates.cmake`, `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt` — registration and sorted rows
- [ ] `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md` — status/progress updates
- [ ] Phase 21 archive restore (tracked `.planning/milestones/v5.0-phases/...`)
- [ ] Pinned ARM toolchain install (environment, not a file)
- [ ] Framework install: none (existing CTest/CMake/Python)

### Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Owner RetroArch session on a permitted host (HLE-25) | Not this phase's success criterion; recorded in close-out | Presentation/playability are subjective/authority-bearing; the managed host denies launch | Owner runs the Phase 54 runbook; `54-OWNER-SESSION.md` stays `blocking-human`; no presentation/playability claim. |
| Local re-profile / jsmolka / libfuturo full runs | HLE-27/28/29 | Rights-bearing/local-only content cannot run in public CI | The agent runs the local commands; raw evidence stays in `private/`/`build/`; only sanitized records are tracked. |

## Security Domain

> `security_enforcement` is `true` (ASVS level 1) in `.planning/config.json`.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No authentication surface. |
| V3 Session Management | no | No web/session surface. |
| V4 Access Control | yes | Tracked records omit private paths, ROM/BIOS/save bytes, and 64-hex digests; the archive restore is a tracked planning directory; no public CI for local-only content. |
| V5 Input Validation | yes | Record gates parse fixed fields and exact literals; `string(JSON ... ERROR_VARIABLE)` for report parsing; the archive preflight uses path containment; no new runtime input surface. |
| V6 Cryptography | yes (identity only) | SHA-256 for fixture/profile/archive identity; no secret-bearing or FIPS-validated module. No new crypto. |

### Known Threat Patterns for the evidence/lane stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Private evidence disclosure | Information disclosure | Raw receipts/ROMs stay in ignored `private/`/`.fixtures`; tracked records carry sanitized fields only; the record gate scans for `/private/`, home paths, 64-hex digests, BIOS/save filenames, and `owner-roms`. |
| Archive path traversal / untrusted archive text | Tampering | `check-installed-consumer.cmake` resolves contained paths and rejects symlinks/escapes; restore from the repository's own branch; do not execute archive content. |
| Gate bypass / inventory mismatch | Tampering | `gbl_inventory_compare` fails configure; sorted rows; the `records` label runs the gate in hygiene; negative controls prove each rule can fail. |
| Overclaim / evidence laundering | Repudiation | Negation-aware overclaim regexes; required no-claim phrases; the Phase 54 replay outcome is recorded exactly; HLE-25 remains `blocking-human`. |
| Rights-bearing content in CI | Information disclosure / legal | jsmolka ROMs and the Phase 21 diagnostic remain local-only; the CI conversion test uses owned synthetic bytes; no ROM/BIOS/save bytes in tracked files. |
| Publication/tag/release without authority | Elevation of privilege / policy | No tag/release/publication; the close-out records the absence and the owner gates. |
| Commercial-title filename policy | Repudiation | Record the Phase 54 `rom_file` filename as an explicit open policy question; do not modify the Phase 54 record or commit bytes/digests. |

## Sources

### Primary (HIGH confidence)

- Repository files read this session:
  - `tests/gates/phase41_measure.py` (harness, evidence roots, rate math, ceiling, exit codes)
  - `tests/gates/phase43_profile.py` (capture/profile, decision, compare, archive/literals context)
  - `tests/gates/phase35_benchmark.py:40` (fixture SHA-256)
  - `scripts/run-local-cpu-suites.sh`, `scripts/derive-local-jsmolka.py`, `tests/gates/jsmolka_case.cmake`
  - `docs/jsmolka-source-audit.md`, `docs/verification.md`, `docs/verify.md`, `docs/evidence-contract.md`, `docs/v14.0-evidence-ceiling.md`
  - `tests/gates/phase49_evidence.py`, `tests/gates/test_phase49_evidence.py`
  - `tests/gates/phase54_replay.py`, `.planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-REPLAY.md`, `.../54-OWNER-SESSION.md`
  - `tests/ci_gates.cmake`, `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt`, `cmake/GblTests.cmake`, `cmake/InventoryCompare.cmake`
  - `adapters/libretro/gamebloke_libretro.c:302-330` (expand5 and BGR555 decode)
  - `include/gamebloke/gamebloke_v1.h`, `include/gamebloke/gamebloke.h`, `profiles/agb.json`, `profiles/agb-hle.json`
  - `.planning/workstreams/bios-less-service-path/phases/54-.../54-RESEARCH.md` (format precedent)
  - `.planning/workstreams/bios-less-service-path/milestones/v14.0-phases/49-.../49-CLOSE-OUT.md`, `49-01-PLAN.md`, `49-VERIFICATION.md`, `v14.0-MILESTONE-AUDIT.md`
- Phase 21 archive via `git show gsd/v4.0-audio:...` (manifest, LIBFUTURO-FIT.md, 21-VERIFICATION.md).
- Temp-worktree archive preflight: `a72dd49c` fails (`invalid notice reference`); `gsd/v4.0-audio` tip passes (`phase21-archive: references verified`).
- Tool/environment checks: `cmake --version`, `ninja --version`, `python3 --version`, `cc --version`, `sh scripts/fetch-toolchain.sh --check`, `git -C ../libfuturo rev-parse HEAD`, `shasum -a 256 profiles/agb.json profiles/agb-hle.json`.

### Secondary (MEDIUM confidence)

- `.planning/research/v15.0-first-visible-session/STACK.md`, `SUMMARY.md`, `PITFALLS.md` — lane definitions, jsmolka counts (91/102/13), RGB24 literals, archive gap, no-threshold guidance.
- `.planning/research/SUMMARY.md:192-208`, `.planning/research/ARCHITECTURE.md:25`, `.planning/research/PITFALLS.md:194` — the 59.737/59.7275 frame-rate distinction.
- GBATEK's printed 59.737 Hz (secondary/community reference, cited via the repository research; not a primary Nintendo document).

### Tertiary (LOW confidence)

- None used as an implementation source. The jsmolka counts and the exact post-fix numbers are marked for binding/measurement, not treated as verified.

## Metadata

**Confidence breakdown:**

- Standard stack: HIGH — existing tools/harnesses were read directly; no new dependency.
- Architecture/patterns: HIGH — the phase41/43, jsmolka, archive, record-gate, and inventory seams were read and (for the archive) executed in a temp worktree.
- jsmolka counts: MEDIUM — research-derived at the pinned revision; must be bound to a tracked source-bound table and re-derived/validated.
- Post-fix numbers: LOW until measured — no threshold, no guess.
- Close-out/ceiling wording: HIGH for the required phrases and the `agb` v16 pin; MEDIUM for the exact final prose (planner's discretion).
- HLE-25/owner session: LOW/blocked — remains `blocking-human`.

**Research date:** 2026-12-10
**Valid until:** 2026-12-24 for the local lane commands/versions and archive/toolchain state (they can change quickly); 2027-01-09 for the stable docs/gate patterns.
