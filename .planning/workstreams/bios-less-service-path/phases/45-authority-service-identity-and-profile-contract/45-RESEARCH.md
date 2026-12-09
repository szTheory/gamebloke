<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Closed registry and profile contract
- The closed HLE service registry lives in a separate authority file,
  `contracts/hle-services.json` (schema `gamebloke.hle-services/1`). It names
  each service, its SWI comment number, accepted ISA encodings, identity basis,
  parameter semantics, and the evidence ceiling. `cpuset` is the only entry.
  — **Reversibility:** costly — it becomes the public contract Phases 46–47 and
  the runner read; changing its shape later means coordinated validator, docs,
  and gate changes.
- `profiles/agb-hle.json` declares `"bios_provider": "hle:cpuset"` and
  `"hle": {"services": ["cpuset"]}`. The profile's service list must exactly
  match the `hle:` names in `bios_provider`: non-empty, duplicate-free, and
  every name present in `contracts/hle-services.json`. An unknown, misspelled,
  duplicate, or empty name is refused at the profile/contract check with the new
  finding `bad-hle-service`; grammar failures keep the existing
  `bad-bios-provider`.
- `profiles/agb-hle.json` starts at `profile_version: 1` as a new profile
  lineage with `id`/`machine` `agb`, `boot` `direct-start`, and `cart.kind`
  `rom-only`. It clones the `agb` v16 policy sections required by the validator
  (timing, bus, ppu, audio, irq/input/power, unmodeled, etc.) without changing
  the `agb` profile, its pins, or its evidence. — **Reversibility:** costly —
  the version is a published profile contract consumed by docs and gates.
- Add `docs/profile-agb-hle.md` as the narrative document for the new profile so
  the existing `CheckProfile.cmake` doc-sync validation applies. Update
  `docs/evidence-contract.md` and the `gbl_bios_provider_valid` comment to state
  that `hle:` names are now checked against `contracts/hle-services.json`
  (the grammar itself is unchanged).

#### Runner and result contract
- The runner gains an optional `--profile PATH` option. With no flag, behavior
  is unchanged: the claim emits `"bios_provider":"none"`, so existing pins and
  results stay byte-identical. With a profile, a small in-tree reader extracts
  and validates `bios_provider`; no general JSON parser is added.
  — **Reversibility:** costly — `--profile` is a public CLI contract used by
  tests and Phase 47's installed-consumer/relocation gate.
- Every grammar-valid provider form passes through verbatim to
  `claim.bios_provider` (`none`, `project-stub`, `hle:<names>`,
  `replacement:<name>@<commit>`, `user-official@<sha256>`). `machine` and `boot`
  remain fixed `agb` / `direct-start`; Phase 45 does not make them
  profile-driven.
- An unknown or malformed provider produces the existing `REFUSED` state with
  `refusal.code: "bad-bios-provider"` and postcondition `guest-not-executed`.
  No new result state or vocabulary entry. — **Reversibility:** costly — result
  contract consumers and gates pin the refusal shape.

#### Decision and identity records
- The G4 decision record is `phases/45-.../45-G4-DECISION.md`, with frontmatter
  mirroring `44-G4-OPTIONS.md`: `gate: G4`, `gate_class: blocking-human`,
  `decision: S1`, `status: authorized`, `decided_by: owner`, `decided_at:
  2026-12-08`. It records that no implementation started before the decision.
- The SWI 0x0B identity record is a separate `45-SWI-0B-IDENTITY.md`: Thumb
  `DF0B` and ARM `SWI #0x0B0000` (`EF0B0000`) both resolve to `CpuSet`; ARM
  `SWI #0x0B` is explicitly not the same service. The identity is labelled
  `secondary-source-qualified` (GBATEK and the GBA BIOS Reference); the primary
  AGB System Call Reference remains unlocated. No primary-source claim.
- Commit the decision record before any implementation commit, so the
  "no implementation before the decision" criterion is provable in history.

#### Decided autonomously
- [Records] Q: "Where does the G4 decision record live?" → Selected: "Phase artifact `45-G4-DECISION.md` with 44-G4-OPTIONS-style frontmatter" — a planning file that can be moved or rewritten cheaply.
- [Records] Q: "Where does the SWI 0x0B identity record live?" → Selected: "Separate `45-SWI-0B-IDENTITY.md`" — planning artifact only.
- [Docs] Q: "Narrative doc for the new profile?" → Selected: "`docs/profile-agb-hle.md` mirroring `docs/profile-agb.md`" — doc-only and locally editable.
- [Result] Q: "Which provider forms pass through?" → Selected: "Every grammar-valid form verbatim after validation" — one emission function; cheap to narrow.
- [Result] Q: "Do machine/boot become profile-driven?" → Selected: "No, bios_provider only" — same.
- [Gate] Q: "How is blocking-human preserved after authorization?" → Selected: "`gate_class: blocking-human` plus `status: authorized`" — metadata field.

### Claude's Discretion
- Exact JSON key names inside `contracts/hle-services.json` beyond the required
  name/SWI/identity-basis fields, the internal reader structure, and the names of
  new CMake gate cases, as long as the documented contracts and refusal codes
  above hold.

### Deferred Ideas (OUT OF SCOPE)
- HLE dispatch and `cpuset` execution semantics — Phase 46.
- Owned synthetic HLE-SWI ROM and installed-consumer/relocation gate — Phase 47.
- Golden Sun replay under `agb-hle` — Phase 48.
- All other BIOS services (`CpuFastSet`, LZ77, `VBlankIntrWait`/`IntrWait`,
  Halt, Div/Sqrt, affine, IRQ vector) — v2 requirements, not this milestone.
- BIOS file execution, save access, real-time, presentation, license/release —
  out of scope owner gates.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-01 | A tracked decision record captures the owner's G4 choice to authorize authored HLE for the named `cpuset` subset and the `agb-hle` profile, with no Nintendo BIOS bytes, no BIOS file, and no public-CI use of private content. | Record shape and frontmatter mirror `44-G4-OPTIONS.md`; commit-order control; proposed machine-checkable text gate. See "Decision and identity records" and "Validation Architecture". |
| HLE-02 | A new opt-in `agb-hle` profile declares the HLE provider and a closed service registry; the existing `agb` v16 profile, its pins, and its no-BIOS evidence remain unchanged. | Exact `CheckProfile.cmake` requirements, `agb.json` section shapes, `bad-hle-service` boundary, doc-sync burden, profile-version conflict, and unchanged-`agb` pin list. See "Profile contract", "Doc-sync", and "Pitfalls". |
| HLE-03 | The runner and result contract report `bios_provider` from the active profile instead of a hardcoded `none`; unknown or malformed providers are refused with a stable result. | Exact `gbl_runner_options`/`main.c`/`run.c`/`result.c` integration points, refusal shape, claim-validity rule, and test seams. See "Runner and result contract" and "Pitfalls". |
</phase_requirements>

# Phase 45: Authority, Service Identity, and Profile Contract - Research

**Researched:** 2026-12-08
**Domain:** GBA emulator profile/contract authority, a closed HLE service registry, and a profile-driven runner claim
**Confidence:** HIGH for the current tree and integration points; MEDIUM for the SWI identity (secondary sources); one blocking design conflict (profile version) is unresolved.

## Summary

The phase is three separable tracks. First, two tracked planning records: the owner's G4 S1 authorization and the SWI 0x0B identity basis. Second, a new opt-in profile pair: `contracts/hle-services.json` (the closed authority), `profiles/agb-hle.json` (the profile), and `docs/profile-agb-hle.md` (the synchronized narrative), with a new `bad-hle-service` profile finding. Third, a runner change: an optional `--profile PATH` that extracts and validates only `bios_provider`, passes every grammar-valid form verbatim into `claim.bios_provider`, and refuses unknown/malformed providers with the existing `REFUSED` + `bad-bios-provider` + `guest-not-executed` shape.

The current tree is unusually explicit about all three. `profiles/agb.json` is the v16 authority with a fixed top-level shape; `CheckProfile.cmake` is a 3,634-line validator that clones almost every policy section and synchronizes a 1,224-line narrative; `gbl_bios_provider_valid` is the one R1 grammar oracle used by both the profile and result validators; the runner hardcodes the claim at `runner/result.c:1853-1855`; and every validator/gate has a positive and negative control with a checked-in test inventory.

**Primary recommendation:** Plan the records first, then the contract/profile, then the runner, with the decision-record commit strictly before any implementation commit. Before writing `profiles/agb-hle.json`, resolve the one blocking contradiction: the locked `profile_version: 1` cannot pass the current validator, which requires `profile_version >= 5` for CPU, `>= 7` for IRQ, `>= 15` for PPU, and `>= 16` for audio. Either add an explicit lineage/contract-version discriminator (recommended) or ask the owner to revise the version to 16. Do not silently choose.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| G4 authorization and SWI identity records | Planning/docs (`.planning/.../phases/45-.../`) | — | These are evidence/authority artifacts, not runtime behavior. |
| Closed HLE service authority | Build/validation (`contracts/hle-services.json` + a validator) | Profile | The registry is data plus a strict reader; the profile must match it. |
| `agb-hle` profile declaration | Configuration (`profiles/agb-hle.json`) | Docs narrative | The profile is the machine-readable authority; the doc is synchronized prose. |
| Profile/registry refusal (`bad-hle-service`) | Build/profile validation (`cmake/CheckProfile.cmake`) | — | Closure is a build-time contract check, not a runtime service lookup. |
| Provider extraction and grammar validation | Runner CLI/host (`runner/main.c`, `runner/run.c`) | — | `--profile` is an untrusted input boundary; the core must not parse JSON. |
| `claim.bios_provider` emission | Runner result contract (`runner/result.c`) | Result validator (`cmake/CheckResult.cmake`) | The claim is a result-schema field; the validator pins the grammar. |
| Service dispatch and `cpuset` execution | Machine core (`src/cpu.c`) | — | Phase 46, explicitly out of scope here. |
| Result contract validation | Build/validation (`cmake/CheckResult.cmake`) | — | Grammar-only; registry membership is a profile-time concern. |

## Project Constraints (from CLAUDE.md)

`.claude/CLAUDE.md` points to `AGENTS.md`; both are actionable for this phase.

- Read `AGENTS.md` first; project-owned GSD records hold current decisions/state. `.planning/bootstrap/` is dated research input, not current authority.
- Do not put commercial game ROMs, Nintendo BIOS bytes, private saves, credentials, or unlicensed test content in source control or public CI. Record each fixture's source, revision, build recipe, digest, license, notices, BIOS requirements, and permitted use. A matching hash proves identity, not redistribution rights.
- Keep deterministic machine behavior separate from host clocks, files, physical controller discovery/mapping, windowing, audio/video presentation, persistent writes, and multiplayer transport.
- Prefer a small, flat dependency tree. Add a dependency only when its concrete value outweighs its lifetime, platform, license, and supply-chain cost. Copy a small helper only when provenance and maintenance ownership are clear.
- Describe accuracy and compatibility by exact machine, BIOS mode, cartridge/save device, optional peripheral, and test evidence. A boot, title screen, test-suite score, matching hash, or agreement with another emulator does not establish broad compatibility or hardware accuracy.
- Use primary/authoritative sources; keep owner decisions, source observations, measurements, inferences, recommendations, and unknowns distinct. Do not transfer another emulator's assumptions, API layout, benchmark, license, unresolved gate, or stop as if it applied to Gamebloke.
- Proceed autonomously on routine reversible decisions. Ask the owner only when the answer changes material product direction, rights, authority, risk, cost, or an irreversible action.
- Keep human verification for judgments/authority the agent cannot establish (subjective playability, physical hardware, rights, publication, credentials). Preserve those as `blocking-human` gates so auto-advance cannot silently approve them. Do not manufacture UAT for behavior already established by automated evidence.
- Target zero owner UAT for objectively machine-checkable behavior. Run useful local CLI/API checks; add integration/guest/installed-consumer/host/smoke checks only when each proves a distinct boundary. If a required tool is missing, check the pinned Docker lane before installing host dependencies.
- Before long/costly hosted CI, run the canonical local workflow and cheap deterministic consistency/selection checks first. Use `act` as best-effort local GitHub Actions replay when it materially shortens feedback; local emulation does not replace hosted qualification.
- Automate useful verification early. Maintain one canonical local command aligned with the fast required CI path. Give important gates a meaningful negative control; missing and skipped checks must be visible.
- At milestone close, keep main green, triage open PRs, update the rolling roadmap and lessons, and target a release only when contents, rights, package readiness, qualification, and publication authority permit it. GSD milestone numbers and software version numbers are separate.
- Rights/security: treat ROMs, BIOS, save data, firmware, memory cards, and cartridge metadata as untrusted or rights-bearing inputs. Validate lengths and declared extents before allocation or state mutation. Refused operations should have documented status and state/buffer postconditions. Never infer permission from a public download, a test-suite license, or a digest.
- Owner-authorized local content is limited to the ignored `private/owner-roms/` tree (including `private/owner-roms/gameplay-test/` regular `.gba` files and exactly `private/owner-roms/gba_bios.bin` for local runtime use). Do not inspect subdirectories or other extensions; do not commit, upload, use in public CI, or redistribute. The 2026-11-30 BIOS authorization does not authorize BIOS support, a profile change, or clear G4.
- Standing PR policy from project memory: one PR per phase, auto-merge on green CI under the main ruleset; do not bypass rules, change settings, or create tags/releases without owner authority.
- Runtime: use Claude for OpenGSD until the owner switches runtimes again; `.planning/config.json` is the source of truth for model/effort routing.

## Standard Stack

### Core
| Library / Tool | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| C17 | project standard (`set(CMAKE_C_STANDARD 17)`, `CMakeLists.txt:60`) | Runner and core | Existing project language. |
| CMake | project floor `3.25`; host `4.4.3` | Build, script-mode validators, CTest | Every contract validator is a CMake script (`cmake/Check*.cmake`). |
| CTest | CMake 4.4.3 | Test registration and lane inventories | All gates register through `gbl_add_test` (`cmake/GblTests.cmake`). |
| Python 3 | `3.8+` (`find_package(Python3 3.8 ...)`, `tests/core.cmake:90`); host `3.15.2` | Gate unit tests (e.g., `tests/gates/test_phase43_profile.py`) | Existing pattern for hermetic text/decision checks. |
| `cmake/GblJson.cmake` | in-tree | Strict JSON load + typed accessors | Rejects comments, trailing commas, trailing content, and duplicate keys (`cmake/GblJson.cmake:157-231`). |
| `cmake/ExpectFail.cmake` | in-tree | Negative-control harness | Every validator reason code is proven able to fail. |
| `tests/gates/json_mutate.cmake` | in-tree | Mutation helpers | `gbl_json_mutate_set/remove` fail on a stale anchor with `mutate: no-match`. |

### Supporting
| Library / Tool | Version | Purpose | When to Use |
|----------------|---------|---------|-------------|
| `gbl_runner_json_string` | in-tree | JSON string escaping | Whenever the provider string is written into a result. |
| `gbl_runner_set_refusal` | in-tree | Stable refusal code + postcondition | Pre-execution profile/provider refusals. |
| `scripts/check-installed-consumer.cmake` | in-tree | Installed-consumer pins | Do not touch in Phase 45; it pins `agb`/16. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Minimal C profile reader | General JSON parser | The locked decision forbids a general parser; a parser adds dependency, attack surface, and a second grammar. |
| Separate `contracts/hle-services.json` | Inline registry in the profile | Locked decision chose a separate authority for Phases 46–47. |
| `--profile PATH` | Build-time header / env var | Locked decision chose explicit, auditable, relocatable CLI input. |
| Reuse `REFUSED` + `bad-bios-provider` | New result state / `bad-profile` | Locked decision preserves the nine-state vocabulary and one refusal code. |

**Installation:** None. No external packages, no new third-party dependencies.

**Version verification:** No package manager versions to verify. The host provides CMake 4.4.3, Apple clang 21.0.0, git 2.41.0, Python 3.15.2, and Node 26.10.0. The project floor is CMake 3.25 and Python 3.8.

## Package Legitimacy Audit

No external packages are installed by this phase. The new files are in-tree JSON/Markdown/CMake/C. The audit is not applicable; there are no npm/PyPI/crates candidates to check.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| — | — | — | — | — | — | Not applicable |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```text
[owner G4 decision S1] ──> 45-G4-DECISION.md  (committed first)
[GBATEK + GBA BIOS Ref] ─> 45-SWI-0B-IDENTITY.md (secondary-source-qualified)

contracts/hle-services.json ──┐
                              ├─> [hle registry validator] ──> hle.lint / hle.nc.*
profiles/agb-hle.json ────────┤
                              ├─> [CheckProfile.cmake] ──> profile.lint.agb-hle
docs/profile-agb-hle.md ──────┘        │
                                       └─ bad name / mismatch / duplicate / empty
                                          └─ profile: bad-hle-service: <detail>

profiles/agb.json (v16) ──> [CheckProfile.cmake] ──> unchanged profile.lint / pins

gamebloke-run --profile PATH
        │
        ├─ main.c parse_options ──> gbl_runner_options.profile_path
        ├─ run.c profile reader ──> extract + validate bios_provider (grammar only)
        │        ├─ valid ──> result.bios_provider = verbatim
        │        └─ invalid/unreadable ──> REFUSED / bad-bios-provider / guest-not-executed
        └─ result.c ──> claim.bios_provider = result.bios_provider (default "none")
```

### Recommended Project Structure

```text
contracts/
├── evidence.json                 # unchanged vocabulary authority
└── hle-services.json             # NEW closed HLE registry (gamebloke.hle-services/1)

profiles/
├── agb.json                      # UNCHANGED v16 profile
└── agb-hle.json                  # NEW opt-in profile (version 1 lineage)

docs/
├── evidence-contract.md          # update the hle: closure statement
├── profile-agb.md                # update the now-false "not checked"/"no other profile" prose
└── profile-agb-hle.md            # NEW synchronized narrative (clone of profile-agb.md)

cmake/
├── CheckContract.cmake           # grammar unchanged; comment updated
├── CheckProfile.cmake            # add hle.services closure check (bad-hle-service)
├── CheckHleServices.cmake        # NEW (recommended) registry schema/membership validator
└── CheckResult.cmake             # no grammar change

runner/
├── main.c                        # --profile parsing/help
├── run.h                         # options + result provider field
├── run.c                         # bounded reader + grammar validation + refusal
└── result.c                      # emit result.bios_provider instead of hardcoded "none"

tests/
├── gates/hle_case.cmake          # NEW (recommended) registry negative/positive controls
├── gates/profile_case.cmake      # add bad_hle_service and agb-hle positives
├── gates/runner_case.cmake       # add --profile CLI cases
├── runner_test.c                 # add in-process profile/provider cases
├── gates.cmake                   # register profile/hle gates
├── core.cmake                    # register runner.profile cases
└── inventory/{ci,hygiene,asan}.txt # update every registered test line
```

### Pattern 1: Authority file + synchronized narrative + validator + controls
**What:** A JSON file is the machine authority; a Markdown file is the narrative; a CMake validator compares them and every reason code has a mutated-copy negative control.
**When to use:** Any profile/contract change in this repo.
**Example:** `profile.lint` runs `CheckProfile.cmake` on `profiles/agb.json` + `docs/profile-agb.md`; `profile.nc.*` mutates a copy (`tests/gates.cmake:247-275`; `tests/gates/profile_case.cmake:383-388`).

### Pattern 2: Build-time closure, runtime grammar
**What:** The closed registry is enforced by the profile validator; the runner only enforces the provider grammar.
**When to use:** Runtime code must stay dependency-free and must not become a second profile validator.
**Why:** `gbl_bios_provider_valid` is shared by the profile and result validators (`cmake/CheckContract.cmake:106-131`; `cmake/CheckResult.cmake:2989-2993`). Making it registry-aware would break result validation, which has no registry argument.

### Pattern 3: Pre-execution refusal with a stable code and postcondition
**What:** Before reading/executing the ROM, a refusal sets `REFUSED`, a reason, `refusal.code`, `refusal.postcondition = guest-not-executed`, and `termination = refused-before-run`.
**When to use:** Any `--profile` failure.
**Example:** `gbl_runner_set_refusal` (`runner/run.c:216-231`) and the `rom-empty`/`fixture-unknown` pattern (`runner/run.c:495-519`, `1249-1251`).

### Anti-Patterns to Avoid
- **Adding a second result state or claim field:** `contracts/evidence.json` pins nine states and six claim fields (`contracts/evidence.json:1-20`); adding a field fails `contract.lint`.
- **Making `gbl_bios_provider_valid` registry-aware:** it is used by `CheckResult.cmake`, which has no registry input; existing result positives (`hle:CpuSet,Div`) would fail.
- **Putting registry lookup in the runner:** the locked decision says the reader extracts only `bios_provider`; closure is a profile lint.
- **Editing `profiles/agb.json`:** it is hashed by local verification scripts and pinned by installed-consumer tests; keep it byte-identical.
- **Writing a short narrative for `agb-hle`:** `gbl__profile_doc_sync` requires the full synchronized section/table set, not a summary.
- **Emitting an invalid provider in `claim.bios_provider` on refusal:** the result would fail its own grammar check; emit `none` on refusal.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON parsing in the runner | A general JSON parser | A bounded, depth-aware extractor for one top-level string key | Locked decision; no dependency; smaller attack surface. |
| JSON strictness in CMake | Ad-hoc string checks | `gbl_json_load` | It already rejects comments, trailing commas, trailing content, and duplicate keys (`cmake/GblJson.cmake:157-231`). |
| Provider grammar | A new regex in C only | Mirror `gbl_bios_provider_valid` exactly; keep the CMake oracle authoritative | Two divergent grammars would accept/refuse different values. |
| Profile/doc cloning | Hand-editing 200 KB / 1,224 lines | Copy `agb.json` / `profile-agb.md`, patch the specific fields, then let the validators prove equality | The validator is the oracle; hand edits drift. |
| Refusal vocabulary | A new state or `bad-profile` code | `REFUSED` + `bad-bios-provider` + `guest-not-executed` | Locked decision; existing consumers/gates pin the shape. |
| JSON escaping | Manual `fputs` of the provider | `gbl_runner_json_string` | Handles escaping and NULL safely. |
| Test inventory | Forgetting a new test | `gbl_add_test` + update `tests/inventory/<lane>.txt` | Configure fails with `inventory: configure-mismatch` otherwise. |

**Key insight:** This phase is mostly contract plumbing. The expensive mistakes are not algorithms; they are contract-shape mismatches (version gates, doc-sync, inventory, grammar parity, claim validity).

## Profile Contract (HLE-02)

### Current `agb` v16 authority (do not change)

`profiles/agb.json:2-7` verbatim:

```json
"schema": "gamebloke.profile/1",
"profile_version": 16,
"id": "agb",
"machine": "agb",
"boot": "direct-start",
"bios_provider": "none",
```

`cart` is `{"kind": "rom-only"}` (`profiles/agb.json:8-10`). The file has these top-level sections and shapes: `timing` (11 keys), `ppu_policy` (37 fields), `bus_policy` (6), `initialization_policy` (6), `cpu_policy` (26), `irq_input_power_policy` (31), `read_policy` (7), `audio_policy` (108), `unmodeled` (13 entries), `timing_model` (7), `waitcnt_policy` (7), `dma_policy` (9). [VERIFIED: profiles/agb.json:1-10 and section starts at lines 11, 68, 237, 262, 270, 319, 369, 378, 509, 586, 4161, 4282]

### What `CheckProfile.cmake` requires beyond `agb.json`

The validator's script-mode entry calls every policy function unconditionally (`cmake/CheckProfile.cmake:3420-3634`). A new profile must therefore be a complete clone, not a partial file. The top-level required fields are enforced in `gbl__profile_required_fields` (`cmake/CheckProfile.cmake:3330-3410`):

| Field | Required value | Validator |
|-------|----------------|-----------|
| `schema` | exactly `gamebloke.profile/1` | `CheckProfile.cmake:3334-3339` |
| `profile_version` | positive integer (and see the version conflict below) | `3330-3352` |
| `id`, `machine` | exactly `agb` | `3354-3361` |
| `boot` | exactly `direct-start` | `3363-3368` |
| `bios_provider` | R1 grammar | `3371-3378`; grammar at `CheckContract.cmake:119-131` |
| `cart` | object, `kind` `rom-only` | `3380-3394` |
| `timing` | object, 11 keys | `3396-3410`; keys at `86-89` |
| `ppu_policy` | object, 37 fields | `1522-1552`; scalars at `1478-1520` |
| `bus_policy` | object, 6 fields | `469-569` |
| `initialization_policy` | object, 6 fields | `1048-1071` |
| `cpu_policy` | object, 26 fields | `1099-1193` |
| `irq_input_power_policy` | object, 31 fields | `1194-1347` |
| `read_policy` | object, 7 fields | `1072-1098` |
| `audio_policy` | object, 108 fields | `1554-1631` |
| `unmodeled` | array, 13 entries | `1884-1964` |
| `timing_model` | object, 7 fields | `728-1047` |
| `waitcnt_policy` | object, 7 fields | `570-651` |
| `dma_policy` | object, 9 fields | `652-727` |
| `hle` | NEW: object with `services` array | new validation; not present in `agb.json` |

The `agb-hle.json` delta should be exactly: `profile_version` (resolved), `bios_provider: "hle:cpuset"`, and `hle: {"services": ["cpuset"]}`. Every other value should be byte-identical to `agb.json` so the synchronized narrative tables remain valid.

The 11 timing keys are `master_clock_hz cycles_per_dot dots_visible dots_hblank dots_per_line cycles_per_line lines_visible lines_vblank lines_per_frame cycles_per_frame hblank_flag_edge_cycle` (`cmake/CheckProfile.cmake:86-89`). `cart` is `{"kind": "rom-only"}` (`profiles/agb.json:8-10`). The remaining section field names are exactly those in `profiles/agb.json`; clone them rather than re-deriving them.

One test-detail gotcha: the validator's success line is hardcoded as `ok (agb v${version}, 11 timing constants, ${um_len} unmodeled)` (`cmake/CheckProfile.cmake:3632`). A new `profile.lint.agb-hle` positive gate must match `agb v1` (or the resolved version), not `agb-hle v1`, unless the success line is deliberately changed (which would break existing positive regexes). Also do not reuse `profile_case.cmake`'s `PROFILE_VERSION` variable for the new profile; it reads `profiles/agb.json` (`tests/gates/profile_case.cmake:66-70`).

### Blocking conflict: `profile_version: 1` vs the current validator

The locked decision says `agb-hle` starts at `profile_version: 1` (`45-CONTEXT.md:37-42`). The current validator requires:

- CPU: `profile_version LESS 5` fails (`cmake/CheckProfile.cmake:1100-1103`).
- IRQ/input/power: `profile_version LESS 7` fails (`1196-1201`).
- PPU: `profile_version LESS 15` fails (`1480-1485`).
- Audio: `profile_version LESS 16` fails (`1562-1572`).

Because the script-mode entry calls all four policy functions unconditionally, a complete cloned profile with version 1 will fail four checks. There is no lineage discriminator in the current profile (`grep` finds no `lineage`/`contract_version` key outside planning notes).

**Resolution options for the planner:**
1. **Recommended:** add an explicit `profile_lineage: "agb-hle"` (default absent = `agb`) and make the four minimum-version checks conditional on lineage. The full cloned sections already satisfy the stronger structural checks; the version minimums are redundant for a complete clone. This preserves `agb` v16 behavior and the locked decision.
2. **Alternative:** add `contract_version: 16` and keep `profile_version: 1`; change the four checks to read `contract_version` with a fallback to `profile_version`. This is semantically cleaner but touches the same four checks plus the doc.
3. **Owner revision:** use `profile_version: 16` for `agb-hle` and record the deviation. This is the smallest validator change but contradicts the discuss decision; do not choose it silently.

Do not lower the minimums globally: that would weaken the `agb` contract and existing negative controls (`profile.nc.bad_version`, `profile.nc.cpu_policy_value` stale-version cases).

### Closed registry shape (recommended)

`contracts/hle-services.json`, schema `gamebloke.hle-services/1`. The exact key names are discretion, but the required content is fixed by CONTEXT: name, SWI comment number, accepted ISA encodings, identity basis, parameter semantics, evidence ceiling. A recommended shape:

```json
{
  "schema": "gamebloke.hle-services/1",
  "services": [
    {
      "name": "cpuset",
      "swi": 11,
      "encodings": { "thumb": "DF0B", "arm": "EF0B0000" },
      "identity_basis": "secondary-source-qualified",
      "identity_sources": [
        "GBATEK BIOS Functions",
        "GBA BIOS Reference, SWI 0x0B CpuSet"
      ],
      "parameters": {
        "r0": "source address; fill value when bit 24 is set",
        "r1": "destination address",
        "r2": "control: bits 0-20 unit count; bit 24 fixed-source fill; bit 26 32-bit units; bits 21-23,25,27-31 ignored"
      },
      "guard": "source start and source end must not lie in 0x00000000-0x01FFFFFF; aborted transfer sets Z",
      "return": "no defined return value",
      "evidence_ceiling": "secondary-source-qualified identity; specification-based semantics; no Nintendo BIOS equivalence"
    }
  ]
}
```

Validation rules the planner should encode:
- Schema exactly `gamebloke.hle-services/1`.
- `services` is a non-empty array of objects.
- Each `name` matches the provider grammar `[A-Za-z0-9_]+`, is unique, and is non-empty.
- `cpuset` is present exactly once for this phase; the registry is closed, so an extra service is a deliberate contract change.
- `swi` is `11` (0x0B) for `cpuset`.
- `encodings.thumb` is `DF0B`; `encodings.arm` is `EF0B0000`.
- `identity_basis` is `secondary-source-qualified`; the sources name GBATEK and the GBA BIOS Reference.
- `evidence_ceiling` is non-empty and contains no primary-source or Nintendo-equivalence claim.

### `bad-hle-service` boundary (profile/contract check)

The new finding is `profile: bad-hle-service: <detail>` (follows the existing `profile: <code>: <detail>` convention; see the reason-code header at `cmake/CheckProfile.cmake:12-77`). The boundary is:

| Situation | Finding |
|-----------|---------|
| `bios_provider` is not grammar-valid (e.g. `hle:`, `hle:a,,b`, `hle:a,`, `M0`, `NONE`, trailing space) | existing `bad-bios-provider` |
| `bios_provider` is `hle:<names>` and `hle.services` is missing/not an object/not an array | `bad-hle-service` |
| `hle.services` contains an empty string or a non-string | `bad-hle-service` |
| `hle.services` contains a duplicate | `bad-hle-service` |
| `hle.services` contains a name not in `contracts/hle-services.json` | `bad-hle-service` |
| `hle.services` set differs from the `hle:` names in `bios_provider` | `bad-hle-service` |
| `bios_provider` is not `hle:` but `hle.services` is non-empty | `bad-hle-service` |
| `bios_provider` is `none` and `hle` is absent | valid (the existing `agb` profile) |

Recommended details (stable strings for tests):
- `hle.services: missing or not an array`
- `hle.services[0]: empty`
- `hle.services[1]: duplicate "cpuset"`
- `hle.services[0]: unknown "cpusett"`
- `bios_provider names ["cpuset"] do not match services ["cpuset","other"]`
- `services declared without an hle provider`

Matching should be a case-sensitive set equality. The provider grammar allows uppercase, but the registry name is canonical lowercase `cpuset`; `CpuSet` in a result test is grammar-only and does not imply registry membership. Order should be preserved for determinism but should not affect equality.

### Doc-sync requirements for the second narrative

`docs/profile-agb-hle.md` must satisfy `gbl__profile_doc_sync` (`cmake/CheckProfile.cmake:3221-3328`). A short narrative will fail. The simplest safe path is to copy the full 1,224-line `docs/profile-agb.md` and patch only:

- the title (`# The agb profile` → `# The agb-hle profile`);
- the single `profile_version: N` line (`docs/profile-agb.md:18` is `profile_version: 16`);
- the `## Machine` prose (it currently says there is no other profile id);
- the `## BIOS provider` prose (`docs/profile-agb.md:39-50`) to `hle:cpuset` and the closed registry;
- any prose that names `agb` as the only/default profile.

The validator requires, at minimum:
- exactly one `profile_version: N` line (`3122-3164`);
- headings `## Bus policy`, `## Initialization policy`, `## Read policy`, `## CPU direct-start policy`, `## CPU instruction scope` (`3242-3256`);
- the exact bus/init/read/CPU/IRQ/timing/PPU/audio/unmodeled tables (`3257-3327`);
- the timing-model, WAITCNT, DMA, timer-edge, timer0-coverage, and unmodeled-hardware-gap tables (`2640-2798`);
- the PPU and audio tables (`2800-3042`);
- no raw HTML outside ignored code/comments (`3230-3238`).

### Unchanged `agb` v16 pins (do not bump)

Keeping `profiles/agb.json` byte-identical keeps these green:
- `tests/retail_triage_local_test.py:95` and `scripts/verify-retail-triage-local.py:34` hash/read `profiles/agb.json`.
- `scripts/check-installed-consumer.cmake:884-887` pins profile `agb`/version `16`.
- `tests/runner_test.c:309` and `2361` assert `"bios_provider":"none"` and profile version 16.
- `tests/gates/result_case.cmake:222-236` reads the profile version dynamically.
- `CMakeLists.txt:21` includes `profiles/agb.json` in the Libretro fingerprint.

Adding `profiles/agb-hle.json` does not affect those because they read the specific `agb.json` path. Do not add `agb-hle.json` to the Libretro fingerprint in Phase 45; that changes build identity and is Phase 47 work.

## Runner and Result Contract (HLE-03)

### Exact integration points

| File / function | Current state | Required change |
|-----------------|---------------|-----------------|
| `runner/run.h:36-61` `gbl_runner_options` | No profile field | Add `const char *profile_path;` (NULL = no profile). |
| `runner/main.c:649-790` `parse_options` | Parses ROM/fixture/cycles/trace/video/audio/input | Add `seen_profile`; parse `--profile PATH`; reject duplicate/empty; no other behavior change. |
| `runner/main.c:125-132` `print_usage` | Usage string | Add `[--profile PATH]`. |
| `runner/main.c:792-825` `--help` | Help text | Add `--profile PATH` description. |
| `runner/run.h:194-243` `gbl_runner_result` | No provider field | Add a bounded provider buffer (e.g. 256 bytes) or `has_bios_provider` + buffer. |
| `runner/run.c:1098-1186` `gbl_runner_execute` | Validates options, then reads ROM | After option validation, before ROM read/guest: read/validate the profile; on failure set `REFUSED` + `bad-bios-provider` + `guest-not-executed` + `refused-before-run`; on success store the verbatim provider. |
| `runner/run.c:216-231` `gbl_runner_set_refusal` | Existing helper | Reuse; no new helper. |
| `runner/result.c:1853-1855` `gbl_runner_write_json` | Hardcodes `"bios_provider":"none"` | Emit `result->bios_provider` via `gbl_runner_json_string`; if empty, emit `"none"` to preserve byte-identical default output. |
| `cmake/CheckResult.cmake:2989-2993` | Grammar-only provider check | No change; `hle:cpuset` already passes. |
| `cmake/CheckContract.cmake:106-131` | Grammar oracle | Keep grammar unchanged; update the comment to say profile-time validation checks names against `contracts/hle-services.json`. |

### Default behavior must stay byte-identical

With no `--profile`, `claim.bios_provider` must remain `"none"`. `tests/runner_test.c:309` asserts the exact substring `"machine":"agb","boot":"direct-start","bios_provider":"none"`; `tests/runner_test.c:2361` asserts the same claim prefix. Initialize the provider to `"none"` before execution and make the writer fall back to `"none"` when the buffer is empty (e.g. manually constructed test results). Do not reorder claim fields.

### Reader requirements (no general parser)

- Read only a bounded prefix (recommend 1 MiB or less); reject oversized/unreadable/missing files.
- Find `bios_provider` only at top-level object depth; do not match a nested key or a string value.
- Reject duplicate `bios_provider` keys (the CMake loader rejects duplicate keys; the C reader should match that strictness).
- Require a JSON string value; reject escapes, embedded NUL, non-UTF-8, and trailing garbage.
- Validate the extracted string with a C mirror of `gbl_bios_provider_valid` (`^none$`, `^project-stub$`, `^hle:[A-Za-z0-9_]+(,[A-Za-z0-9_]+)*$`, `^replacement:[a-z0-9][a-z0-9._-]*@[0-9a-f]{40}$`, `^user-official@[0-9a-f]{64}$`). Anchor the whole string; no trailing newline/space.
- On success, pass the string verbatim. On any failure, refuse before guest execution.

### Claim-validity rule on refusal

If the provider is invalid, the result is `REFUSED` with `refusal.code: "bad-bios-provider"` and `refusal.postcondition: "guest-not-executed"`. The `claim.bios_provider` field must still be grammar-valid or `CheckResult.cmake` will reject the result. Emit `"none"` on refusal; the refusal code carries the failure. Do not emit the invalid provider string.

### What stays fixed

`claim.machine` remains `agb`, `claim.boot` remains `direct-start`, `claim.cart` remains `rom-only`, and `input_timeline`/`evidence` are unchanged. `GBL_RUNNER_PROFILE_VERSION` remains `16` (`runner/run.h:17`); the audio observation hardcodes `"profile":{"id":"agb","version":16}` (`runner/result.c:1705-1706`) and `phase10.profile_version` uses the same define (`runner/run.c:863`, `1136`). Phase 45 does not make these profile-driven. If `agb-hle` is active, the nested observations still describe the `agb` v16 machine policy; only `claim.bios_provider` reflects the active profile. Document this limitation.

### Install/relocation boundary

`CMakeLists.txt:632` installs only `bin/gamebloke-run` (`install(TARGETS gamebloke-run RUNTIME DESTINATION bin)`); no profile or registry file is installed. `--profile PATH` reads a caller-supplied path, so the installed consumer owns relocation of the profile. The existing `runner.relocation` gate (`tests/core.cmake:65-82`; `tests/gates/runner_relocation.cmake`) installs only the executable, moves the prefix, and compares exact JSON/trace bytes with no profile; Phase 45 must not change that behavior. Phase 47's installed-consumer/relocation gate must copy `profiles/agb-hle.json` (and `contracts/hle-services.json` if the runner ever reads it) into the sandbox and invoke the installed binary with `--profile`. Do not add the new profile to the install set in Phase 45 unless the phase intends to ship it; that changes the install inventory and the relocation gate.

### Refusal code for missing/unreadable profile

The locked decision pins `bad-bios-provider` for unknown/malformed providers. A missing/unreadable/oversized profile file is not explicitly decided. Recommended: map all `--profile` read/parse/validate failures to `REFUSED` + `bad-bios-provider` + `guest-not-executed` so there is one stable refusal vocabulary and one test surface. An alternative is `MISSING`/`profile-file-not-found`, but that adds a second shape and is not required. This is an open question for the planner (see below).

## Decision and Identity Records (HLE-01)

### G4 decision record

Path: `.planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-G4-DECISION.md`.

Frontmatter must include (mirroring `44-G4-OPTIONS.md:1-9`):
`gate: G4`, `gate_class: blocking-human`, `decision: S1`, `status: authorized`, `decided_by: owner`, `decided_at: 2026-12-08`.

Body must state:
- S1 authorizes original, specification-based HLE for the named `cpuset` subset and the `agb-hle` profile.
- No Nintendo BIOS bytes, no BIOS file, and no private content in public CI.
- No implementation started before the decision was recorded.
- Rights: write original code from specifications; do not copy HLE from mGBA, VBA-M, emibios, or retail-BIOS disassembly; do not use the owner BIOS as a source of disassembly or bytes.

Commit order is a success criterion. The plan must make the decision-record commit the first implementation-adjacent commit of the phase, before the profile/registry/runner commits. A small text gate can assert the frontmatter and required phrases; it cannot prove git history, so the plan must also sequence commits.

### SWI 0x0B identity record

Path: `45-SWI-0B-IDENTITY.md`.

Required content:
- Thumb `DF0B` and ARM `SWI #0x0B0000` (`EF0B0000`) both resolve to `CpuSet`.
- ARM `SWI #0x0B` (`EF00000B`) is explicitly not the same service: the GBA BIOS interprets only the upper 8 bits of the 24-bit ARM comment.
- Identity label: `secondary-source-qualified` (GBATEK and the GBA BIOS Reference).
- The primary AGB System Call Reference remains unlocated; no primary-source claim.
- The numeric SWI is primary-observable from the Phase 44 trace; the service name and parameter roles are secondary-source-qualified.

External basis:
- GBATEK BIOS Functions: “In ARM mode, only the upper 8bit of the 24bit comment field are interpreted.” and “When invoking SWIs from inside of ARM state specify SWI NN*10000h, instead of SWI NN as in THUMB state.” [CITED: https://problemkaputt.de/gbatek-bios-functions.htm]
- GBA BIOS Reference, SWI 0x0B CpuSet: SWI `0x0B`; r0 source / fill value, r1 destination, r2 control (bits 0–20 unit count, bit 24 fill, bit 26 16/32-bit, bits 21–23/25/27–31 ignored); count 0 no-op; source below `0x02000000` aborts with Z set; no defined return. [CITED: https://retrointernals.github.io/gba-bios-reference/swi_0B_CpuSet/]
- ARM7TDMI encoding: `EF0B0000` = cond `1110`, SWI `1111`, comment `0x0B0000`; `EF00000B` = comment `0x00000B`. [CITED: ARM7TDMI TRM https://documentation-service.arm.com/static/5e8e1323fd977155116a3129]

The Phase 44 evidence already records the first stop as Thumb SWI `0x0B` at PC `0x08006864` after 265 instructions / 34,935 cycles, and notes the ARM encoding is `SWI #0x0B0000`, not `SWI #0x0B`. Verbatim from `44-G4-OPTIONS.md:11-21`: `first_stop_kind: swi`, `swi_isa: thumb`, `swi_comment: 0x0b`, `stop_pc: 0x08006864 (exception-trace)`, `backup_region_access: none-observed (up-to-first-stop records=12118)`, `loader_admission: admitted`, `profile: agb direct-start bios-none rom-only`. [VERIFIED: .planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/44-G4-OPTIONS.md:11-21] The milestone scope states the stop occurred “after 265 instructions / 34,935 cycles”. [VERIFIED: .planning/research/V14.0-MILESTONE-SCOPE.md:44-70]

## Common Pitfalls

### Pitfall 1: `profile_version: 1` cannot pass the current validator
**What goes wrong:** The new profile is a complete clone but fails CPU/IRQ/PPU/audio version minimums.
**Why it happens:** The four policy functions enforce `>=5`, `>=7`, `>=15`, `>=16` unconditionally (`cmake/CheckProfile.cmake:1100-1103`, `1196-1201`, `1480-1485`, `1562-1572`).
**How to avoid:** Resolve with a lineage/contract-version discriminator or an owner revision before writing the profile.
**Warning signs:** `profile: cpu-policy-value: profile_version: expected 5 or later`, `audio-policy-value: profile_version: expected 16 or later`.

### Pitfall 2: A short `agb-hle` narrative fails doc-sync
**What goes wrong:** The new doc passes a human read but fails `profile: doc-no-section` / `doc-missing-id` / stale-row findings.
**Why it happens:** `gbl__profile_doc_sync` requires the full synchronized section/table set (`cmake/CheckProfile.cmake:3221-3328`).
**How to avoid:** Clone the full `docs/profile-agb.md` and patch only the title/version/provider/prose.
**Warning signs:** `profile: doc-no-section`, `profile: timing-model-doc: missing ...`, `profile: audio-policy-doc: missing or stale row`.

### Pitfall 3: Confusing `bad-hle-service` with `bad-bios-provider`
**What goes wrong:** A grammar failure is reported as `bad-hle-service`, or an unknown name is reported as `bad-bios-provider`.
**Why it happens:** The grammar oracle and the registry closure are separate checks.
**How to avoid:** Keep `gbl_bios_provider_valid` grammar-only; use `bad-hle-service` only for registry/membership/duplicate/empty/mismatch.
**Warning signs:** Tests assert the wrong code; docs list the wrong boundary.

### Pitfall 4: Duplicate or empty names pass silently
**What goes wrong:** `hle:cpuset,cpuset` or `["cpuset",""]` is accepted because the grammar allows duplicates and the validator only checks membership.
**Why it happens:** The grammar explicitly allows duplicates (`CheckContract.cmake:112-118`); closure must reject them.
**How to avoid:** Enforce non-empty, duplicate-free, and exact set equality in the profile check.
**Warning signs:** A negative control with `hle:cpuset,cpuset` passes.

### Pitfall 5: Making `gbl_bios_provider_valid` registry-aware
**What goes wrong:** Existing result positives (`hle:CpuSet,Div`) fail, and `CheckResult.cmake` has no registry argument.
**Why it happens:** The grammar is shared by profile and result validation (`CheckContract.cmake:106-131`; `CheckResult.cmake:2989-2993`).
**How to avoid:** Keep the grammar pure; add a separate profile-time closure check.
**Warning signs:** `result.pos.bios_provider_forms` fails after a grammar change.

### Pitfall 6: Editing `profiles/agb.json`
**What goes wrong:** Local verification scripts, installed-consumer pins, and runner tests break.
**Why it happens:** The file is hashed/pinned in several places (`tests/retail_triage_local_test.py:95`, `scripts/check-installed-consumer.cmake:884-887`, `tests/runner_test.c:309,2361`).
**How to avoid:** Add `agb-hle.json`; do not touch `agb.json`, its formatting, or its version.
**Warning signs:** Digest mismatch, `profile version` assertion failures, installed-consumer failure.

### Pitfall 7: A required new `CheckProfile` argument breaks old invocations
**What goes wrong:** Phase 8–14 selection tests invoke `CheckProfile.cmake` with exactly `PROFILE DOC REGISTRY VOCAB` (e.g. `tests/gates/phase11_selection.cmake:377`).
**Why it happens:** Script mode requires exactly the four variables (`cmake/CheckProfile.cmake:3422-3428`).
**How to avoid:** Make any new `HLE` argument optional; only the `agb-hle` lint passes it.
**Warning signs:** `profile: usage: -DHLE= is required` in old tests.

### Pitfall 8: Forgetting the test inventory
**What goes wrong:** Configure fails with `inventory: configure-mismatch`.
**Why it happens:** `gbl_add_test` records every test and `gbl__check_inventory` compares it to `tests/inventory/<lane>.txt` (`cmake/GblTests.cmake`).
**How to avoid:** Update `tests/inventory/ci.txt`, `hygiene.txt`, and `asan.txt` for every new test in the lane that registers it.
**Warning signs:** `registered but not listed` / `listed but not registered`.

### Pitfall 9: Emitting an invalid provider in the claim on refusal
**What goes wrong:** The result is `REFUSED` but `CheckResult.cmake` rejects `claim.bios_provider`.
**Why it happens:** The claim is still validated on refused results.
**How to avoid:** Emit `"none"` on refusal; the refusal code carries the failure.
**Warning signs:** `result: bad-bios-provider: claim.bios_provider` on a refusal receipt.

### Pitfall 10: Breaking the byte-identical default
**What goes wrong:** Existing pins/results change when no `--profile` is passed.
**Why it happens:** The writer emits a different provider or reorders fields.
**How to avoid:** Default `"none"`, fall back to `"none"` when the buffer is empty, and do not reorder the claim.
**Warning signs:** `tests/runner_test.c:309,2361` fail; relocation byte comparisons fail.

### Pitfall 11: Claiming `agb-hle` version 1 in nested result fields
**What goes wrong:** `audio.profile.version` and `phase10.profile_version` still say 16 while the active profile says 1.
**Why it happens:** `GBL_RUNNER_PROFILE_VERSION` is a compile-time `16` (`runner/run.h:17`) and the audio writer hardcodes `16` (`runner/result.c:1705-1706`).
**How to avoid:** Keep Phase 45 to `claim.bios_provider` only; document that nested observations remain the `agb` v16 machine policy.
**Warning signs:** A reviewer reads the result as claiming `agb-hle` v1 everywhere.

### Pitfall 12: Stale prose in the existing profile docs
**What goes wrong:** `docs/profile-agb.md:49` says hle names are not checked, and `## Machine` says there is no other profile id; both become false.
**Why it happens:** The docs were written for a single profile.
**How to avoid:** Update the prose without changing `agb.json` or its synchronized tables; or scope the statements explicitly to the grammar/result validator.
**Warning signs:** Docs contradict the new validator and profile.

### Pitfall 13: Case sensitivity (`cpuset` vs `CpuSet`)
**What goes wrong:** The registry has `cpuset`, the profile says `CpuSet`, and membership fails.
**Why it happens:** The provider grammar allows both cases; the registry is case-sensitive.
**How to avoid:** Canonicalize on lowercase `cpuset`; keep `CpuSet` only in grammar-only result tests.
**Warning signs:** `bad-hle-service: unknown "CpuSet"`.

### Pitfall 14: A naive `strstr` profile reader
**What goes wrong:** It matches a nested key, a string value, a comment-like text, or a duplicate key.
**Why it happens:** The profile is JSON, not a line format.
**How to avoid:** Depth-aware key scan, duplicate rejection, bounded read, strict string extraction.
**Warning signs:** A profile with `{"note":"bios_provider":"hle:evil"}` is accepted.

### Pitfall 15: Committing implementation before the G4 record
**What goes wrong:** Success criterion 1's history claim is false.
**Why it happens:** The plan interleaves code and records.
**How to avoid:** Commit `45-G4-DECISION.md` first; then the identity record; then implementation.
**Warning signs:** `git log` shows a profile/runner commit before the decision record.

## Code Examples

> The user requested no implementation code. The blocks below are contract shapes and exact commands, not C/CMake implementation.

### Recommended `contracts/hle-services.json` shape
See "Closed registry shape" above. It is a JSON authority, not code.

### Required `profiles/agb-hle.json` delta
```json
{
  "profile_version": 1,
  "bios_provider": "hle:cpuset",
  "hle": { "services": ["cpuset"] }
}
```
All other top-level sections are cloned from `profiles/agb.json` unchanged. If the version conflict is resolved with a lineage field, add that field here.

### Exact verification commands
```sh
cmake --preset ci
cmake --build --preset ci
ctest --test-dir build/ci -R '^(profile|hle|contract|result|runner)\.' --output-on-failure
ctest --test-dir build/ci --output-on-failure
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Runner hardcodes `"bios_provider":"none"` (`runner/result.c:1853-1855`) | `--profile PATH` extracts/validates the provider; claim reflects it | Phase 45 | Existing no-flag output stays byte-identical. |
| `hle:` names are grammar-only, unchecked (`CheckContract.cmake:112-118`) | Closed registry closure at profile time (`bad-hle-service`) | Phase 45 | Unknown/duplicate/empty names are refused before execution. |
| One `agb` v16 profile and one narrative | Opt-in `agb-hle` profile with a second synchronized narrative | Phase 45 | `agb` v16 remains untouched; new lineage is explicit. |
| Result vocabulary has nine states | Same nine states; reuse `REFUSED` + `bad-bios-provider` | Phase 45 | No new result state or claim field. |

**Deprecated/outdated:**
- The sentence “Names inside an `hle:` list are not checked against a table of BIOS calls” (`docs/evidence-contract.md:62`; `docs/profile-agb.md:49`; `cmake/CheckContract.cmake:117-118`) is outdated for profile validation. Keep it true for the grammar/result validator and add the profile-time closure statement.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `profile_version: 1` can be made to pass without weakening `agb` v16 by adding a lineage/contract-version discriminator. | Profile contract | If the owner/planner instead uses 16, the locked decision is contradicted; if the validator is weakened globally, `agb` controls break. |
| A2 | Missing/unreadable/oversized `--profile` files should be `REFUSED` + `bad-bios-provider` + `guest-not-executed`. | Runner contract | A different choice (MISSING/usage error) changes the stable refusal shape and tests. |
| A3 | The registry should pin exactly `cpuset` for this phase; adding services is a deliberate contract change. | Closed registry | If the validator allows arbitrary registry entries, the “closed” set can expand silently. |
| A4 | `hle.services` matching is case-sensitive set equality; order does not affect equality but is preserved for determinism. | Profile contract | If order is significant, the profile/registry comparison and tests change. |
| A5 | The canonical registry name is lowercase `cpuset`; `CpuSet` remains grammar-only in result tests. | Profile contract | Case mismatch causes `bad-hle-service` or dispatch mismatch in Phase 46. |
| A6 | Nested result fields (`audio.profile.version`, `phase10.profile_version`) remain `16` in Phase 45; only `claim.bios_provider` is profile-driven. | Runner contract | If the phase is expected to report the active profile version everywhere, the result schema and gates expand. |
| A7 | The new profile's `hle` section is the only new top-level key; no other profile-driven fields. | Profile contract | If `machine`/`boot` become profile-driven, the locked decision is contradicted. |
| A8 | A small text gate for the G4/SWI records is worth adding; otherwise the records are review-only. | Validation | If no gate is added, criteria 1–2 rely on review and commit order. |
| A9 | `agb.json` remains byte-identical; the new profile is a separate file. | Profile contract | Any edit to `agb.json` breaks hashes/pins. |
| A10 | A C grammar mirror is acceptable duplication; a shared test-vector file is optional. | Runner contract | Divergent C/CMake grammars could accept/refuse different values. |

**If this table is empty:** Not empty; A1 is the blocking design decision.

## Open Questions (RESOLVED)

All six questions are resolved by the locked decisions in `45-CONTEXT.md` (`## Implementation Decisions`); the resolutions below record which decision closed each one.

1. **How should `profile_version: 1` coexist with the validator's minimums?**
   - What we know: The validator requires >=5/7/15/16 (`cmake/CheckProfile.cmake:1100-1103`, `1196-1201`, `1480-1485`, `1562-1572`).
   - What's unclear: Whether the owner prefers a lineage/contract-version field or a version revision.
   - Recommendation: Add `profile_lineage` (default `agb`) and gate the four minimums by lineage; keep `agb` behavior unchanged. If the owner rejects validator changes, use `profile_version: 16` and record the deviation.
   - **Resolution (locked):** `contract_version: 16` on `agb-hle`, with the four minimum sites reading `contract_version` and falling back to `profile_version`. The `profile_lineage` recommendation was NOT adopted.

2. **What refusal code should a missing/unreadable profile file use?**
   - What we know: `bad-bios-provider` is pinned for unknown/malformed providers.
   - What's unclear: Whether a missing file is a provider failure or a missing-input state.
   - Recommendation: Use `REFUSED` + `bad-bios-provider` + `guest-not-executed` for one stable vocabulary; document it.
   - **Resolution (locked):** Distinct codes `profile-missing` and `profile-unreadable` (same `REFUSED` + `guest-not-executed`), matching the repo's `rom-empty`/`rom-too-short` style. The single-code recommendation was overridden.

3. **Where should the registry validator live?**
   - What we know: `CheckProfile.cmake` is the profile validator; `CheckContract.cmake` is the vocabulary validator.
   - What's unclear: Whether to add a new `CheckHleServices.cmake` or fold the registry into `CheckProfile.cmake`.
   - Recommendation: Add `CheckHleServices.cmake` for schema/membership (`hle:` codes) and call it from `CheckProfile.cmake` for the `bad-hle-service` profile finding. This gives a clean `hle.lint` gate and keeps `CheckProfile` focused.
   - **Resolution (locked):** A separate `cmake/CheckHleServices.cmake` authority validator, as recommended.

4. **Should `docs/profile-agb.md` prose be updated?**
   - What we know: Its `## Machine` and `## BIOS provider` prose becomes false with a second profile.
   - What's unclear: Whether the owner considers prose edits part of “`agb` v16 unchanged.”
   - Recommendation: Update only the false prose; do not change `agb.json` or its synchronized tables. Record that the JSON/pins/evidence are untouched.
   - **Resolution (locked):** Prose-only update; `agb.json`, synchronized tables, pins, and evidence stay untouched.

5. **Should the new profile be added to the Libretro source fingerprint?**
   - What we know: `CMakeLists.txt:21` includes only `profiles/agb.json`.
   - What's unclear: Whether Phase 47 wants the new profile in the build identity.
   - Recommendation: No in Phase 45; Phase 47 owns the installed-consumer/relocation identity.
   - **Resolution (locked):** Not in Phase 45; Phase 47 owns installed-consumer/relocation identity, as recommended.

6. **Should `--profile profiles/agb.json` be accepted?**
   - What we know: Its provider is `none`, so the result would be byte-identical to no flag.
   - What's unclear: Whether the CLI should reject a redundant profile.
   - Recommendation: Accept it; it is a valid profile and makes the flag uniform.
   - **Resolution (locked):** Accept it; the flag is uniform, as recommended.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CMake | Build + script validators | ✓ | 4.4.3 (floor 3.25) | — |
| C compiler | Runner/core | ✓ | Apple clang 21.0.0 | Pinned Linux Docker lane if needed |
| git | Commit-order control, hygiene | ✓ | 2.41.0 | — |
| Python 3 | Gate unit tests | ✓ | 3.15.2 (floor 3.8) | — |
| Node | Not required | ✓ | 26.10.0 | — |
| Docker | Not required for Phase 45 | — | — | `scripts/linux-lane.sh` if a pinned lane is needed |

**Missing dependencies with no fallback:** None.

**Missing dependencies with fallback:** None.

## Validation Architecture

> `workflow.nyquist_validation` is `true` in `.planning/config.json`; this section is included.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | CTest + CMake script validators + a C unit harness (`tests/runner_test.c`) + Python gate unit tests |
| Config file | `CMakePresets.json`; test registration in `tests/core.cmake`, `tests/gates.cmake`, `tests/ci_gates.cmake` |
| Quick run command | `cmake --preset ci && cmake --build --preset ci && ctest --test-dir build/ci -R '^(profile|hle|contract|result|runner)\.' --output-on-failure` |
| Full suite command | `ctest --test-dir build/ci --output-on-failure` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| HLE-01 | G4 record has the required frontmatter/phrases; identity record has the required encodings/basis | unit (text gate) | `ctest --test-dir build/ci -R '^gates\.phase45\.(decision|identity)\.unit$'` | ❌ Wave 0 |
| HLE-02 | `agb` v16 lint unchanged; `agb-hle` lint passes; `bad-hle-service` refuses unknown/duplicate/empty/mismatch | contract/gate | `ctest --test-dir build/ci -R '^(profile\.(lint|nc\.bad_hle_service|pos\.)|hle\.|contract\.lint)'` | ❌ Wave 0 for `hle.*` and `agb-hle`; ✅ existing `profile.lint` |
| HLE-02 | `agb-hle` narrative syncs with the profile | contract/gate | `ctest --test-dir build/ci -R '^profile\.lint\.agb-hle$'` | ❌ Wave 0 |
| HLE-03 | `--profile` valid forms pass verbatim; invalid forms refuse with `bad-bios-provider`; no flag stays `none` | unit/integration | `ctest --test-dir build/ci -R '^runner\.(unit|profile|profile\.cli|result_contract)$'` | ❌ Wave 0 for `runner.profile*`; ✅ `runner.unit`/`runner.result_contract` |
| HLE-03 | Result claim grammar accepts `hle:cpuset` and refuses malformed providers | contract/gate | `ctest --test-dir build/ci -R '^result\.(pos\.bios_provider_forms|nc\.bad_bios_provider)$'` | ✅ existing |
| HLE-03 | `agb` v16 pins/results remain unchanged | integration | `ctest --test-dir build/ci -R '^(runner\.result_contract|runner\.relocation|profile\.lint)$'` | ✅ existing |

### Sampling Rate
- **Per task commit:** the quick selector above (profile/hle/contract/result/runner).
- **Per wave merge:** full `ctest --test-dir build/ci`.
- **Phase gate:** full suite green before `/gsd-verify-work`; plus `hygiene.tree` and the canonical local workflow.

### Wave 0 Gaps
- [ ] `tests/gates/hle_case.cmake` — registry schema/membership positives and negatives (if the separate validator is chosen).
- [ ] `tests/gates/profile_case.cmake` — `bad_hle_service` variants and the clean `agb-hle` positive.
- [ ] `tests/gates/runner_case.cmake` — `--profile` CLI positive/negative cases.
- [ ] `tests/runner_test.c` — in-process provider extraction/validation cases.
- [ ] `tests/gates/phase45_decision.cmake` (or Python) — G4/SWI record text gate.
- [ ] `tests/inventory/ci.txt`, `hygiene.txt`, `asan.txt` — every new test line.
- [ ] `docs/profile-agb-hle.md` — full synchronized narrative.
- [ ] `contracts/hle-services.json`, `profiles/agb-hle.json` — new authorities.

## Security Domain

> `security_enforcement` is `true` in `.planning/config.json`; ASVS level 1.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No authentication surface. |
| V3 Session Management | no | No sessions. |
| V4 Access Control | no | No authorization surface; the profile is caller-supplied. |
| V5 Input Validation | yes | Strict JSON loader; bounded profile read; whole-string provider grammar; duplicate/empty/unknown name refusal; JSON escaping. |
| V6 Cryptography | no | No new cryptography; existing SHA-256 is unchanged. |
| V12 File Upload | no | No upload; `--profile` is a read-only local path. |

### Known Threat Patterns for this stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Duplicate JSON keys / parser confusion | Tampering | `gbl_json_load` rejects duplicate keys; the C reader rejects duplicate `bios_provider`. |
| Unbounded profile read / DoS | Denial of service | Bound the read; reject oversized files. |
| Nested or string-embedded fake `bios_provider` | Spoofing | Depth-aware top-level key scan; strict string extraction. |
| Result JSON injection | Tampering | `gbl_runner_json_string` for the provider. |
| Registry spoofing / silent expansion | Elevation of privilege | Closed registry + validator; exactly `cpuset` for this phase. |
| Evidence laundering (BIOS/private content) | Repudiation | No BIOS bytes/private content; registry is specification text; evidence ceiling. |
| False claim (active profile vs nested fields) | Repudiation | Only `claim.bios_provider` is profile-driven; document nested fields remain `agb` v16. |

## Sources

### Primary (HIGH confidence)
- `profiles/agb.json:2-10` — schema/version/id/machine/boot/provider/cart verbatim.
- `cmake/CheckContract.cmake:106-131` — R1 grammar and the “names not checked” comment.
- `cmake/CheckProfile.cmake:12-77`, `1099-1103`, `1194-1201`, `1478-1485`, `1554-1572`, `3221-3328`, `3330-3410`, `3420-3634` — reason codes, version minimums, doc sync, required fields, script entry.
- `cmake/CheckResult.cmake:2989-2993` — result claim grammar check.
- `runner/run.h:17`, `36-61`, `194-243` — profile version, options, result struct.
- `runner/main.c:125-132`, `649-790`, `792-825` — usage, parse, help.
- `runner/run.c:216-231`, `1098-1186`, `1249-1251` — refusal helper and pre-execution refusals.
- `runner/result.c:1705-1706`, `1853-1855` — audio profile hardcode and claim emission.
- `tests/runner_test.c:309`, `2361` — exact `bios_provider:"none"` assertions.
- `tests/gates.cmake:243-275`, `383-440` — profile/result gate registration.
- `tests/gates/profile_case.cmake:383-388`, `1905-1982` — profile positives/negatives.
- `tests/gates/result_case.cmake:1496-1505`, `1627-1640`, `222-236` — provider result cases and profile read.
- `tests/gates/runner_case.cmake:145-146` — audio profile id/version assertions.
- `tests/inventory/ci.txt:1152-1186`, `1237-1257`; `tests/inventory/asan.txt:977-994`; `tests/inventory/hygiene.txt:112-141` — inventory requirements.
- `docs/evidence-contract.md:40`, `51-65` — R1 forms and the “names not checked” sentence.
- `docs/profile-agb.md:18`, `29-52` — version line, machine/boot/provider/cart prose.
- `docs/verify.md:465-505` — validator reason-code list.
- `contracts/evidence.json:1-20` — pinned claim fields and states.
- `CMakeLists.txt:21`, `226-237`, `632`, `641-659` — fingerprint, profile version, install, runner test wiring.
- `.planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/44-G4-OPTIONS.md:1-21` — G4 frontmatter and trace evidence.
- `.planning/research/V14.0-MILESTONE-SCOPE.md:44-70`, `159-206` — milestone scope and evidence ceiling.
- `.planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-CONTEXT.md:19-93` — locked decisions.

### Secondary (MEDIUM confidence)
- GBATEK BIOS Functions — ARM upper-8-bit comment rule and `SWI NN*10000h` syntax: https://problemkaputt.de/gbatek-bios-functions.htm [CITED]
- GBA BIOS Reference, SWI 0x0B CpuSet — service number, parameters, guard, return: https://retrointernals.github.io/gba-bios-reference/swi_0B_CpuSet/ [CITED]
- ARM7TDMI Technical Reference Manual — ARM SWI encoding: https://documentation-service.arm.com/static/5e8e1323fd977155116a3129 [CITED]

### Tertiary (LOW confidence)
- None. The only unverified items are the design choices in the Assumptions Log, not factual claims about the tree.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependencies; the in-tree tools are read directly.
- Architecture / integration points: HIGH — exact files, functions, and line ranges read this session.
- Profile/doc contract: HIGH for the validator requirements; MEDIUM for the `profile_version: 1` resolution because it is an unresolved design decision.
- Runner/result contract: HIGH for the integration points and refusal shape; MEDIUM for the missing-file refusal choice (A2).
- SWI identity: MEDIUM — GBATEK and the GBA BIOS Reference are secondary sources; the primary AGB System Call Reference is unlocated.
- Pitfalls: HIGH — each is grounded in a current file/line or an existing gate.

**Research date:** 2026-12-08
**Valid until:** 2027-01-07 (30 days for stable in-tree contracts; re-check external SWI sources if the identity record is challenged).
