# Phase 39: Gate Hardening - Research

**Researched:** 2026-12-05
**Domain:** CTest/CMake registration of Python gate unit tests, receipt `validate` subcommands, fresh-clone behavior of `private/`-dependent gates (stdlib Python + CMake only)
**Confidence:** HIGH (all findings come from reading repo files and running the commands in this session; the few judgment calls are tagged `[ASSUMED]`)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
None. CONTEXT.md `## Decisions` contains only the Claude's-Discretion paragraph below.

### Claude's Discretion
All implementation choices are at Claude's discretion - pure infrastructure phase. Constraints from AGENTS.md and the v12 scope note apply: one canonical local command aligned with the fast required CI path; each gate gets a meaningful negative control; missing and skipped checks must be visible; cheap deterministic checks run before long suites; `private/` content is never committed or used in public CI; run the full local `cmake --workflow --preset ci` before the PR.

### Deferred Ideas (OUT OF SCOPE)
None - discussion stayed within phase scope.

Specifics (CONTEXT.md): "Planning must carry verification early: a deliberately broken gate must fail the lane, and malformed, stale-digest, and wrong-schema receipts each need a rejecting negative control." Scope cap: "Plumbing only: no product behavior, no new emulator capability. Capped at the items phases 40-41 depend on."
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| GATE-01 | Python gate unit tests run under CTest and are listed in the CI inventory so a regression fails `CI required` | "Registration" + "Owner-pin trap" sections: exact CMake file, `gbl_add_test` call shape, inventory rows, broken-gate control design |
| GATE-02 | Each consumed receipt kind (fast, lane, measure-cost) has a `validate` subcommand rejecting malformed, stale-digest, wrong-schema receipts, with negative control | "Receipt kinds" table (real schemas read from code and from real receipts) + validate design + control matrix |
| GATE-03 | On a fresh clone without `private/`, every dependent gate exits with a documented, tested "local-only evidence missing" result, not a crash or false pass | "Fresh-clone matrix" (measured by running every command in a `git clone --shared` with no `private/`) + single-choke-point fix + temp-tree test design |
</phase_requirements>

## Summary

All of Phase 39 fits in the existing `ci` CTest lane with no workflow change. `tests/core.cmake:90` already does `find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)` inside `if(GBL_LANE STREQUAL "ci")` and `CMakeLists.txt:706` includes `tests/core.cmake` before `tests/gates.cmake` (`CMakeLists.txt:926`), so `${Python3_EXECUTABLE}` is already defined where new registrations go [VERIFIED: tests/core.cmake:89-96, CMakeLists.txt:926]. The two existing test files run in ~0.06 s (20 tests, OK) from `tests/gates` as cwd and touch only temp dirs, never `private/` [VERIFIED: ran `python3 -B -m unittest test_phase37_arm test_phase37_compare`, "Ran 20 tests ... OK"]. CI job budget is unaffected (about 1 s added to builds budgeted at 720 s / 840 s [VERIFIED: cmake/CiJobBudgets.cmake:25-36]). Do NOT add a `run:` step to `ci.yml`: `scripts/check-workflow.sh` allow-lists heavy-lane `run:` lines to `cmake --workflow --preset <name>`, the toolchain install guard, and the single ARM lane command [VERIFIED: scripts/check-workflow.sh:246-262].

The one real trap is the **owner-pin guard**: `tests/inventory/ci.txt` must change for GATE-01 (new test rows), but it is listed in `OWNER_FILES` of both gate scripts and `verify_owner_overlays` refuses any live drift from the Phase 35 private supplement except `AGENTS.md`. Today live `ci.txt` is byte-identical to the supplement copy [VERIFIED: `cmp` printed "same"; `preflight` prints "preflight ok; 10 owner files checked"]. Adding rows makes `phase37_arm.py preflight`, `fast`/`admitted` (and so `scripts/verify-phase37-fast.sh`, the configured `workflow.test_command`) fail with `owner-file-drifted`. The supplement cannot be re-pinned: its bytes and sha256 are bound by the Phase 35 receipt rows and `copy_supplements` refuses any digest/size/mode difference [VERIFIED: tests/gates/phase37_compare.py:251-274, 339-361]. The fix must be in the gate: treat `tests/inventory/ci.txt` like `AGENTS.md` (live drift recorded, not refused), with an updated widening guard and `CMakeLists.txt` remaining the refusing negative control. Register the new tests in `tests/gates.cmake`/`tests/ci_gates.cmake` (not owner files) and do not touch `CMakeLists.txt`.

GATE-03 audit (run in a fresh `git clone --shared`, no `private/`): only `arm preflight` and `scripts/verify-phase37-fast.sh` give the documented `private-evidence-missing` refusal today. `arm measure-cost` crashes with an uncaught `CompareError` traceback (exit 1); `compare preflight --self-test`, `collect`, `collect --smoke`, `ci-selector-check` exit 2 with opaque or wrong codes (`unsafe-input-path`, raw `[Errno 2] ... private`); `arm fast/admitted` would create `private/<scratch>` or raise `io-error`. Fix with one choke point per script (`main()` guard before any side effect) emitting the same token and message already used by `owner_preflight`.

**Primary recommendation:** Add one new test module for the arm `validate` subcommand plus a fresh-clone CLI test module, register each of the four Python modules as its own `gbl_add_test` in the `ci` lane only, add a Python mutation-control driver that copies the gate modules to a temp dir, breaks them, and requires the unit tests to fail for the named reason, and make `tests/inventory/ci.txt` live-unchecked-but-recorded in `phase37_arm.py` so the Phase 37 fast route keeps working.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Python gate unit tests under CTest | Build/test registry (CMake `gbl_add_test`) | CI inventory snapshot (`ci.txt`) | CTest is the only path heavy lanes are allowed to run tests [VERIFIED: check-workflow.sh:246-262] |
| Receipt `validate` | Gate script (`phase37_arm.py`, stdlib Python) | Unit tests (hermetic synthetic receipts) | Producer owns schema; validator lives beside producer and shares `canonical`/`sha_file`/`read_json` |
| Fresh-clone "local-only evidence missing" | Gate script entry (`main()` choke point) | Wrapper `scripts/verify-phase37-fast.sh` (already preflights first) | Must refuse before any side effect (mkdir under `private/`, git, build) |
| Deliberately-broken-gate control | CTest negative control (Python driver on a temp copy) | Preset `stopOnFailure` | Control proves unit tests detect mutations of the real gate source |
| Documentation of the result | `docs/verification.md` (not an owner file) + `--help`/docstring | Error text itself | Message already says "local-only"; keep token stable |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python 3 stdlib (`unittest`, `tempfile`, `json`, `hashlib`, `subprocess`) | host 3.15.2 locally; CI uses hosted `python3` already required by `tests/core.cmake:90` (floor 3.8 declared) | Gate unit tests, validators, controls | Existing gates and tests are stdlib-only by policy; "No Python requirement is added to CI" doc in `tests/ci/job_budget_cases.py` is about not adding a new requirement, and `find_package(Python3 ... REQUIRED)` is already in the ci lane [VERIFIED: tests/core.cmake:90, python3 --version] |
| CMake / CTest | 4.4.3 local; project floor 3.25 [VERIFIED: CMakeLists.txt:1] | `gbl_add_test`, presets, inventory compare | Existing mechanism |
| `cmake/ExpectFail.cmake` | in-repo | Optional negative-control wrapper (`-DCMD/-DARGS/-DREGEX`) | Existing pattern for controls [VERIFIED: cmake/ExpectFail.cmake] |

### Supporting
None. No external packages.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Per-file `python -m unittest <module>` ctest entries | One `unittest discover` entry | Per-file gives one inventory row and one failure name per module; discover hides which module vanished (a deleted test module would not fail inventory). Use per-file. |
| New `ci.yml` step running the tests | CTest only | Workflow policy gate refuses non-preset `run:` lines in heavy lanes; also duplicates work. CTest only. |
| Re-pinning the Phase 35 supplement | Live-unchecked treatment of `ci.txt` | Re-pin impossible without invalidating the Phase 35 receipt (digest-bound). |

**Installation:** none (stdlib only).

**Version verification:** `python3 --version` -> `Python 3.15.2`; `cmake --version` -> 4.4.3; `ninja --version` -> 1.13.2 (this host). CI hosts: unverified beyond `find_package(Python3 3.8 REQUIRED)` already passing in the existing ci lane.

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none: phase installs no external packages) | - | - | - | - | n/a | n/a |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
cmake --workflow --preset ci
  configure: GblTests.cmake gbl_add_test records "<name> <labels>" per test
             -> deferred gbl_inventory_compare vs tests/inventory/ci.txt  (mismatch/unsorted = configure FATAL)
  build
  ctest --preset ci (excludes label ^post$, jobs 4, stopOnFailure, noTests=error, writes build/ci/junit.xml)
     |-- gates.phase37.arm.unit        python -B -m unittest test_phase37_arm        (cwd tests/gates)
     |-- gates.phase37.compare.unit    python -B -m unittest test_phase37_compare
     |-- gates.phase37.receipts.unit   validate: positive + malformed / stale-digest / wrong-schema / ceiling negatives
     |-- gates.phase37.fresh_clone.unit  temp tree WITHOUT private/ -> run each dependent CLI -> exit 2 + token, no side effects
     |-- gates.python.nc.* / pos.*     driver copies modules to build/ temp, mutates one line, unittest MUST fail for named test
  ctest --preset ci-post: inventory.junit -> scripts/check-junit.sh junit.xml vs ci.txt (missing/extra/duplicate/failed/skipped)

phase37_arm.py main():
  parse -> [needs private?] --yes--> require_private_evidence(ROOT) --missing--> ArmError private-evidence-missing (exit 2, before any mkdir/git)
        \--no (self-test, validate, lane, check-selector)--> dispatch
phase37_compare.py main(): same guard for preflight/collect/collect --smoke/ci-selector-check/validate
```

### Recommended Project Structure
```
tests/gates/
  phase37_arm.py              # + validate subcommand, + require_private_evidence, LIVE_UNCHECKED gains ci.txt
  phase37_compare.py          # + require_private_evidence in main()
  test_phase37_arm.py         # update widening guard + loop that assumes only AGENTS.md is unchecked
  test_phase37_compare.py     # + guard tests
  test_phase37_receipts.py    # NEW: validate positive/negative matrix (hermetic)
  test_phase37_fresh_clone.py # NEW: temp tree w/o private/, subprocess CLI table
  python_gate_controls.py     # NEW: mutation-control driver (CASE arg)
tests/gates.cmake or tests/ci_gates.cmake  # registrations (ci lane only), NOT CMakeLists.txt
tests/inventory/ci.txt        # sorted rows added (LC_ALL=C order)
docs/verification.md          # short "Local-only gate evidence" section (not an owner file)
```

### Pattern 1: Registration (ci lane only)
**What:** Mirror `retroarch.setup.preflight` and `ci.*` registrations.
**When to use:** each Python module and each control.
**Example:**
```cmake
# Source: tests/core.cmake:89-96 (existing Python registration) and tests/ci_gates.cmake:39-47
if(GBL_LANE STREQUAL "ci")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)   # idempotent; already done in core.cmake
  foreach(module IN ITEMS arm compare receipts fresh_clone)
    gbl_add_test(
      NAME gates.phase37.${module}.unit
      LABELS gate unit
      COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase37_${module}
      WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
    set_tests_properties(gates.phase37.${module}.unit PROPERTIES TIMEOUT 60)
  endforeach()
endif()
```
Names must match `^[a-z0-9][a-z0-9._-]*$` and LABELS are mandatory [VERIFIED: cmake/GblTests.cmake:20-27]. Existing label vocabulary to reuse: `gate`, `unit`, `control`, `positive` (counts in ci.txt: gate 66, unit 131, control 259, positive 39). The test names `gates.*` are not in use [VERIFIED: grep of ci.txt prefixes]. Inventory row format `<name> <labels sorted, comma-joined>` e.g. `gates.phase37.arm.unit gate,unit`; rows must be in `LC_ALL=C` order; they fall between the `fetch.*` block and `hygiene.hook` (lines ~969-970 of ci.txt). Insert, then let `cmake --preset ci` verify (unsorted/mismatch is a configure FATAL) [VERIFIED: cmake/InventoryCompare.cmake].

### Pattern 2: Mutation-style negative control (deliberately broken gate)
**What:** `python_gate_controls.py CASE` copies `phase35_benchmark.py`, `phase36_profile.py`, `phase37_arm.py`, `phase37_compare.py`, and the `test_phase37_*.py` modules into `build/.../gate-controls/<case>/tests/gates/`, applies ONE exact-count string replacement to a copy (`assert text.count(anchor) == 1`, else print `mutate: no-match` and exit nonzero, like the workflow controls), runs `python -B -m unittest <module>` there with `PYTHONDONTWRITEBYTECODE=1`, and requires non-zero exit plus a named failing test in output. A `clean` case runs the unmutated copy and requires pass (positive control).
**Suggested mutations (each caught today by a named test):**
- `LIVE_UNCHECKED = frozenset({"AGENTS.md"})` widened to include `CMakeLists.txt` -> `test_cmakelists_is_the_build_relevant_negative_control` and widening guard fail. (After this phase's change the anchor text is the new two-member set; keep the control anchored on the real line.)
- In `phase37_compare.py`, break result-masking rejection (change code `"ci-test-result-masking-property"` or drop `"WILL_FAIL"` from the masked set) -> `test_preview_rejects_result_masking_properties_on_selected_tests` fails.
- In the new validator, accept a wrong schema string -> receipts unit test fails.
**Names:** `gates.python.nc.broken_arm`, `gates.python.nc.broken_compare`, `gates.python.nc.broken_validate` (labels `control gate`), `gates.python.pos.clean_copy` (labels `gate positive`).
Why a driver and not only `WILL_FAIL`: `WILL_FAIL` and the other result-masking properties are explicitly rejected by the gates' own selectors [VERIFIED: phase37_arm.py:57-60 RESULT_MASKING_PROPERTIES], and the project pattern is `ExpectFail`-style reason matching, not exit-code inversion.

### Pattern 3: Receipt `validate` (one subcommand, three kinds)
**What:** `phase37_arm.py validate --kind {fast,lane,cost} --receipt PATH [--expect-sha256 HEX]`. `--kind` is required (wrong-schema needs an expectation to be wrong against). Implemented as a pure function `validate_receipt(kind, raw_bytes, receipt_dir) -> summary` so unit tests need no files beyond tmp. Exit 0 prints one line with path, sha256, kind, status; exit 2 prints `phase37-arm: refused validate: <code>: <detail>` via the existing `ArmError` handler [VERIFIED: phase37_arm.py:1611-1613].
**Checks, in order (cheap first):**
1. File: regular, not symlink, size cap, via existing `sha_file` semantics (`unsafe-file`, `file-too-large`) [VERIFIED: phase37_arm.py:97-103]. Parse with the existing strict parser (rejects `NaN`/`Infinity`, invalid JSON -> `report-malformed`) [VERIFIED: phase37_arm.py:106-117]. Reject non-object top level and duplicate keys (use `object_pairs_hook`).
2. `schema` equals the kind's exact string (table below) -> else `receipt-wrong-schema`.
3. Required keys present with expected types (table) -> else `receipt-malformed`.
4. `status` is a passing status for the kind (`passed` for fast/lane, `measured` for cost) -> else `receipt-not-passing` (a `refused` receipt is a valid receipt but not consumable evidence).
5. Digest fields match `^[0-9a-f]{64}$` -> `receipt-malformed`; `--expect-sha256` equals sha256 of the file bytes -> `receipt-digest-mismatch` (consumer pins the digest printed by the producer: `receipt=... sha256=...`).
6. Stale digests: every `retained_reports` entry whose `path` exists (and resolves inside the receipt directory or the repo `build/`/`private/` roots; reject others) must hash to its recorded `sha256` (and `size` when present) -> `stale-digest: <name>`. Fast receipts: `task_driver_sha256` must equal `sha_file(phase37_arm.py)` -> `stale-driver`. Missing report files are reported visibly as `retained-report-absent: <name>` and fail only under `--require-files` (see Pitfall 5).
7. Ceiling fields (Phase 41 will state ceilings): cost requires `records.local_only is True` and `records.hosted_cost_proven is False` and `records.source_match is True`; fast/lane require `error is None` and `owner_state.unchanged is True` (top-level `owner_state` for lane and cost; for fast it is `result.owner_state` [VERIFIED: real fast.json result keys]) -> `receipt-ceiling-violated`.
**Hermeticity:** the validator must not call `modules()`/git/`private/`; it must work on a fresh clone and in CI.

### Anti-Patterns to Avoid
- **Editing `CMakeLists.txt`, `tests/gates/contract_case.cmake`, `cmake/CheckContract.cmake`, `contracts/evidence.json`, `docs/evidence-contract.md`, `docs/retroarch-first-use.md`, `adapters/libretro/gamebloke_libretro.c`, `tests/libretro_frontend_test.c`:** all are in `OWNER_FILES` and refuse live drift (only `AGENTS.md` and, after this phase, `ci.txt` are exempt) [VERIFIED: phase37_arm.py:41-50].
- **Editing `tests/gates/phase35_benchmark.py`:** `prepare_cost_candidate` requires the baseline helper's sha256 to equal the Phase 35 receipt row (`baseline-helper-row-mismatch`) and `allow_candidate_collection_overlay` rewrites it by exact anchor [VERIFIED: phase37_arm.py:205-262, 1155-1160]. Do not touch it. Leave `phase36_profile.py` alone too (`[ASSUMED]` safe either way; no reason to edit).
- **Running python without `-B`:** `.gitignore` has no `__pycache__`/`*.pyc` rule [VERIFIED: grep returned nothing], so bytecode would show as untracked files in `hygiene.tree` (scans tracked plus untracked-not-ignored). Use `-B` and set `PYTHONDONTWRITEBYTECODE=1` for child processes.
- **Putting registrations in the hygiene lane:** `ci_gates.cmake`/`gates.cmake` are included for both `ci` and `hygiene`, and the hygiene lane has no Python guarantee. Guard with `if(GBL_LANE STREQUAL "ci")` so `tests/inventory/hygiene.txt` stays unchanged.
- **Relying on `private/` in any CTest:** CI is itself a fresh clone; tests must build synthetic trees in temp dirs (the existing `Tree` helper is the model).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Inventory/selection checks | A parallel list of expected tests | `gbl_add_test` + `tests/inventory/ci.txt` + `scripts/check-junit.sh` | Configure-time compare and post-step junit compare already detect missing/extra/duplicate/skipped/disabled |
| Strict JSON, sha, safe file read | New parsers | `read_json`, `sha_bytes`, `sha_file`, `canonical` in `phase37_arm.py` (and `safe_regular` in compare) | Already reject NaN, symlinks, oversize |
| Negative-control reason matching | Exit-code inversion / `WILL_FAIL` | Driver that matches a stable reason string (pattern of `ExpectFail.cmake`) | Project forbids result-masking properties in selected tests |
| Fresh-clone simulation | Mutating the developer's real `private/` | Temp tree with copied modules and no `private/` | Hermetic; identical result locally and in CI |

**Key insight:** every piece (registration, inventory, strict JSON, refusal types, reason-code controls) already exists; Phase 39 only wires gate tests into it and adds three small validators plus one entry guard.

## Runtime State Inventory

> Not a rename/refactor phase. Omitted. One migration-like item is covered under Pitfall 1 (owner-pin drift of `ci.txt`).

## Receipt kinds (read from code and from real private receipts)

| Kind | Schema string | Producer | Passing status | Key fields (verbatim) | Digests inside |
|------|---------------|----------|----------------|------------------------|----------------|
| fast | `gamebloke.phase37-arm-fast/1` [VERIFIED: phase37_arm.py:735] | `run_admitted` via `fast` | `passed` (refused receipts also written with `status: "refused"`, lines 774, 799) | `schema,status,created_utc,source,host,task_driver_sha256,owner_overlay_hashes,toolchain_cache,inherited_seconds,inherited_run,stages,result,error,total_elapsed_seconds,canonical_total_seconds`; `result` keys: `cleanup,collection,junit,owner_state,retained_reports,selection,test_log,witnesses` [VERIFIED: real receipt run-phase38-fast-.../fast.json] | `task_driver_sha256`, `source.{diff_sha256,status_sha256,runtime_manifest_sha256,input_hashes,...}`, `owner_overlay_hashes` (10 OWNER_FILES), `result.retained_reports.{collection,junit,test_log}.{path,sha256}` |
| lane | `gamebloke.phase37-arm-lane/1` [VERIFIED: phase37_arm.py:937] | `run_lane` (the CI ARM job) | `passed` / `refused` | `schema,status,created_utc,source,host,workflow_steps,stages,required_test,junit,collection,test_log,junit_path,collection_path,witnesses,retained_reports,error,owner_state,total_elapsed_seconds` [VERIFIED: real cost-after.lane.json] | `retained_reports.*.sha256`; `source.input_hashes` (includes `tests/gates/phase37_arm.py`) |
| cost | `gamebloke.phase37-arm-cost/1` [VERIFIED: phase37_arm.py:1485] | `measure_cost` | `measured` / `refused` (line 1483) | `schema,status,created_utc,baseline_ref,records,cleanup,owner_state,retained_reports,error,total_elapsed_seconds`; `records` keys include `before,after,candidate_match,critical_path_delta_seconds,local_only,hosted_cost_proven,source_match,status,owner_overlays,task_overlays` [VERIFIED: real cost.json run-cost-20261205T044343Z] | `retained_reports.{before,after}.{collection,junit,test_log,lane_receipt}.{path,sha256,size}` (cost) |

Not in scope for GATE-02 (not in the CONTEXT list): comparison, smoke, ci-selector-check, phase35-collection receipts. `phase37_compare.py validate --receipt` already exists for the comparison receipt and also needs `private/` [VERIFIED: phase37_compare.py:2307-2333]; it only needs the GATE-03 guard.

Real-receipt notes relevant to design:
- Lane receipts embed `retained_reports` paths in a scratch directory that is deleted after a cost replay (e.g. `.../gamebloke-phase37-arm-cost-8e8fd3bcf3/after/build/phase37-arm/updated-lane.log`), while the copies kept beside `cost.json` have different names. A validator cannot assume those lane paths exist (see Pitfall 5).
- Cost receipt `retained_reports` entries carry `path, sha256, size` and point at files that exist beside `cost.json` (including `lane_receipt`). Those can be hash-checked.
- Real positive samples exist locally for an optional, clearly-skipped local-only smoke check, but CTest must not depend on them.

## Fresh-clone matrix (measured)

Method: `git clone --shared` of the repo into the session scratchpad, no `private/`, run each entry point [VERIFIED: probe run in this session].

| Command | Today | Defect | Target |
|---------|-------|--------|--------|
| `phase37_arm.py preflight` | exit 2, `refused preflight: private-evidence-missing: private evidence missing: <path> (private/ is gitignored, so this route is local-only and cannot run from a fresh clone)` | none (documented already) | keep |
| `scripts/verify-phase37-fast.sh` | same refusal (runs `preflight` first) | none | keep; add test |
| `phase37_arm.py self-test` | exit 0 | none (does not need `private/`) | keep (not dependent) |
| `phase37_arm.py lane` | not probed (needs toolchain/build); code path reads no `private/` [VERIFIED: phase37_arm.py:858-968] | none | keep (runs in CI) |
| `phase37_arm.py measure-cost` | **traceback, exit 1**: uncaught `CompareError unsafe-input-path: Phase 35 receipt: missing...` | crash | guard in `main()` -> exit 2 + token |
| `phase37_arm.py fast` / `admitted` | `fast` refuses on missing `build/ci` first; with a build, `safe_receipt`/`scratch.mkdir` under `private/` would raise `io-error` or create dirs | wrong order, side effects | guard before `safe_receipt` |
| `phase37_compare.py preflight --self-test` | exit 2 `unsafe-input-path` | undocumented code | token |
| `phase37_compare.py collect`, `collect --smoke`, `ci-selector-check` | exit 2 `[Errno 2] No such file or directory: '<root>/private'` | opaque | token |
| `phase37_compare.py validate` | exit 2 `unsafe-receipt` (no receipt) | depends on authorities/`private/` for real receipts | token when `private/` missing and a comparison receipt is requested |
| `phase35_benchmark.py`, `phase36_profile.py` | take explicit `--receipt`/path args; argparse errors if absent | out of scope (historical, explicit-path validators) | document as out of scope; do not edit phase35 |

**Recommended contract:** exit code 2 (the existing refusal code), stderr line `<tool>: refused preflight: private-evidence-missing: private evidence missing: <path> (private/ is gitignored, so this route is local-only and cannot run from a fresh clone)`, stdout empty, no directory or file created, no subprocess started. Same token and phrase as `owner_preflight` so the existing unit tests and docs keep one definition `[ASSUMED: owner has not specified a distinct exit code; exit 2 matches all other refusals]`.

**Implementation:** extract the first loop of `owner_preflight` (lines 1527-1538) into `require_private_evidence(root)` that raises `ArmError("preflight","private-evidence-missing", ...)`. Call it from `main()` for `admitted`, `fast`, `measure-cost` before dispatch (and still from `owner_preflight`). In `phase37_compare.py` add the same check raising `CompareError("private-evidence-missing", ...)` at the top of the `try` in `main()` for `preflight`, `collect` (both forms), `ci-selector-check`, `validate`. Keep the required-path list identical in both files and assert equality of the two lists and messages in a unit test. Note `compare.main()` calls `modules()` before its `try`; the guard goes inside the `try` but the temp-tree test must therefore copy `phase35_benchmark.py` and `phase36_profile.py` too. Also make `arm.main()` handle a stray `CompareError`: catch it where compare calls leak (or wrap `compare.load_authorities`) so no gate path can print a Python traceback.

**Test:** `test_phase37_fresh_clone.py` builds a temp root containing copies of the four gate modules under `tests/gates/` and `scripts/verify-phase37-fast.sh`, with no `private/`. For each dependent command assert returncode 2, stderr contains `private-evidence-missing` and `local-only`, stdout empty, `Traceback` absent, and the temp root has no `private/` directory afterwards. Add a control that the same table with a minimal complete `private/` fixture (the existing `Tree`) passes the guard (so the guard is not just "always refuse"). A command added to the argparse tables without a row in the test must fail (iterate `argparse` choices and require each to be classified dependent/not-dependent).

## Owner-pin trap (details and recommended resolution)

- `OWNER_FILES` (both scripts) includes `tests/inventory/ci.txt` [VERIFIED: phase37_arm.py:41-47, phase37_compare.py:58-64]. `verify_owner_overlays` refuses `owner-overlay-mismatch` unless `rel in LIVE_UNCHECKED` [VERIFIED: phase37_arm.py:1508-1520]. `owner_preflight` converts that to `owner-file-drifted` [VERIFIED: phase37_arm.py:1554-1561]. `verify-phase37-fast.sh` runs `preflight` first [VERIFIED: scripts/verify-phase37-fast.sh:47].
- Why exempting `ci.txt` is safe for measurement validity: baseline and candidate trees are reconstructed from the Phase 35 base head plus the receipt-bound supplement bytes, never from live `ci.txt` [VERIFIED: phase37_compare.py:339-361]; the ARM route builds the `diagnostics` lane whose inventory is `diagnostics*.txt`, and `core.cmake` reads `ci.txt` only for lanes `ci`/`asan` [VERIFIED: tests/core.cmake:432-436, cmake/GblTests.cmake:5-9]; the CI test build in compare uses the reconstructed (supplement) `ci.txt`. In `measure-cost`, live `ci.txt` is overlaid identically onto the before and after clones and the cost lane is `diagnostics-arm` [VERIFIED: phase37_arm.py:1274-1279, 865].
- **Recommended change:** `LIVE_UNCHECKED = frozenset({"AGENTS.md", "tests/inventory/ci.txt"})` with the comment updated (ci.txt only enumerates ci-lane tests; ARM route never reads it). Keep `OWNER_FILES` unchanged so `owner_fingerprint` still detects mid-run changes. Update `test_widening_guard` (currently `assertEqual(arm.LIVE_UNCHECKED, frozenset({"AGENTS.md"}))`) and `test_every_other_owner_file_still_refuses` (loops over every owner file except AGENTS.md and expects refusal; skip all of `LIVE_UNCHECKED`) [VERIFIED: tests/gates/test_phase37_arm.py:47-77]. `CMakeLists.txt` stays the build-relevant negative control. Add a test that a drifted `ci.txt` passes and is recorded with `matches: false` (mirrors `test_agents_drift_passes_and_is_recorded`).
- Because this relaxes an existing guard, record it in the plan as a deliberate decision with the justification above. It is a reversible verification-internal choice (AGENTS.md: proceed autonomously on routine reversible decisions) but flag in the Assumptions Log.

## Common Pitfalls

### Pitfall 1: `ci.txt` edit silently breaks the Phase 37 fast route
**What goes wrong:** `sh scripts/verify-phase37-fast.sh` (also `.planning/config.json` `workflow.test_command`) now fails `owner-file-drifted` after the first inventory row is added.
**Why:** see Owner-pin trap. **How to avoid:** land the `LIVE_UNCHECKED` change in the same plan, before or with the inventory edit. **Warning signs:** `phase37-arm: refused preflight: owner-file-drifted: owner build file tests/inventory/ci.txt drifted ...`. Verify locally with `python3 -B tests/gates/phase37_arm.py preflight` after the edit.

### Pitfall 2: Unsorted or mismatched inventory
**What goes wrong:** configure fails `inventory: unsorted` or `inventory: configure-mismatch ... registered but not listed` [VERIFIED: cmake/InventoryCompare.cmake]. **How to avoid:** insert rows in `LC_ALL=C` byte order (compare whole line `name labels`); labels in the row are the sorted comma-joined set; re-run `cmake --preset ci`. Also `check-junit.sh` later fails `inventory: missing` if a registered test does not run, so a test dropped from CTest fails the lane too.

### Pitfall 3: Tests that import by name need the right sys.path
`import phase37_arm` works only when `tests/gates` is the cwd/start dir. Use `WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates"` with `-m unittest test_phase37_<name>` [VERIFIED: ran exactly this locally]. Controls that copy modules to a temp dir must run with that dir as cwd. Note `ROOT = Path(__file__).resolve().parents[2]` in both gate modules: in a copied temp tree `ROOT` is the temp root, which is exactly what the fresh-clone test wants.

### Pitfall 4: Bytecode / working-tree pollution
See anti-patterns: always `-B`; children inherit `PYTHONDONTWRITEBYTECODE=1`; write all scratch under `${CMAKE_BINARY_DIR}` (ignored `/build*/`) or `tempfile`.

### Pitfall 5: Retained-report paths that no longer exist
Lane receipts from a cost replay name deleted scratch paths. Default `validate` must not hard-fail on absent report files; it must say so (`retained-report-absent`) so a skipped check is visible (AGENTS.md: "missing and skipped checks must be visible"), and offer `--require-files` for consumers that need them. Containment: do not hash arbitrary paths from a receipt; accept only paths inside the receipt's directory or the repo `build/`/`private/` trees (path traversal / arbitrary-file-read guard).

### Pitfall 6: Editing `phase37_arm.py` changes `task_driver_sha256` and input hashes
Expected and correct (fast receipts bind the driver hash; `TASK_FILES` overlays carry the files into the cost "after" tree). Old real receipts will report `stale-driver`; unit tests must compute the current hash rather than hard-code one. Do not add new files to `TASK_FILES` (cost overlay set equality is enforced: `task-overlay-set-mismatch`) [VERIFIED: phase37_arm.py:271-272, 972-974].

### Pitfall 7: CI time and policy
Four small unit modules plus 4 controls add about 1-3 s total on a build job budgeted 720 s (ubuntu) / 840 s (macos) [VERIFIED: cmake/CiJobBudgets.cmake:25-36]. No change to `cmake/CiJobBudgets.json`, `ci.yml`, `scripts/check-workflow.sh`, or `tests/ci/*` is needed (those are also in `TASK_FILES`, so leaving them untouched avoids more overlay hash churn). The `ci` test preset has `stopOnFailure: true` and `noTestsAction: error` [VERIFIED: CMakePresets.json:100-110], so a failing gate test fails `cmake --workflow --preset ci` and therefore the `build` jobs that `CI required` needs [VERIFIED: ci.yml `needs: [changes, hygiene, title, build, asan, diagnostics]`].

### Pitfall 8: Fast selector scripts and ci.txt
`tests/gates/phase11-14_selection.cmake` and `audio_guest.cmake` read `ci.txt` for specific control rows (`phase12.selection.control gate,ppu,time`, `ppu.blank ...`, absence of `audio.guest.local`) [VERIFIED: phase12_selection.cmake:567-571, phase14_selection.cmake:855-883, audio_guest.cmake:626-631]. New rows do not interfere, but run `sh scripts/verify-phase13-fast.sh --bin build/ci` / phase14/15 helpers or the full workflow after the edit; `[ASSUMED]` that the Phase 12-15 "exact CTest manifest" checks key on named selectors, not total test count (not fully traced).

## Code Examples

### Hermetic CLI refusal check (fresh-clone test shape)
```python
# Source: derived from tests/gates/test_phase37_arm.py Tree helper + probe run in this session
import subprocess, sys, tempfile, shutil, unittest
from pathlib import Path

GATES = Path(__file__).resolve().parent
COPY = ("phase35_benchmark.py", "phase36_profile.py", "phase37_arm.py", "phase37_compare.py")

def fresh_root(tmp):
    root = Path(tmp)
    (root / "tests/gates").mkdir(parents=True)
    for name in COPY:
        shutil.copy2(GATES / name, root / "tests/gates" / name)
    return root          # no private/ here

def run(root, script, *argv):
    env = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
    return subprocess.run([sys.executable, "-B", str(root / "tests/gates" / script), *argv],
                          cwd=root, env=env, capture_output=True, text=True, timeout=60)

class FreshClone(unittest.TestCase):
    def test_measure_cost_refuses_without_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = fresh_root(tmp)
            r = run(root, "phase37_arm.py", "measure-cost",
                    "--baseline-ref", "0" * 40, "--receipt", "build/x/cost.json")
            self.assertEqual(r.returncode, 2)
            self.assertIn("private-evidence-missing", r.stderr)
            self.assertIn("local-only", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertFalse((root / "private").exists())
            self.assertFalse((root / "build").exists())   # guard runs before safe_receipt mkdir
```

### Validate negative controls (shape)
```python
# Source: design for this phase; schema strings verified in phase37_arm.py:735,937,1485
def mutate(doc, path, value): ...               # deep-copy then set
cases = {
  "malformed-json":  b'{"schema": ',                          # -> report-malformed
  "nan-constant":    b'{"x": NaN}',                           # -> report-malformed
  "wrong-schema":    kind_doc | {"schema": "gamebloke.phase37-arm-lane/1"},   # fast receipt claiming lane -> receipt-wrong-schema
  "missing-key":     drop(kind_doc, "owner_state"),           # -> receipt-malformed
  "refused-status":  kind_doc | {"status": "refused"},        # -> receipt-not-passing
  "stale-report":    # write receipt + retained file, then change file bytes -> stale-digest
  "stale-driver":    kind_doc | {"task_driver_sha256": "0" * 64},  # fast only -> stale-driver
  "ceiling":         # cost with records.hosted_cost_proven True -> receipt-ceiling-violated
}
# Positive control: each kind built by a helper from current sha_file values validates (exit 0).
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Python gate tests run by hand (`python3 -m unittest` locally only) | Registered per-module in the ci lane inventory | this phase | regressions in gate logic fail `CI required` |
| Receipts trusted by path/hash printed in a log | `validate --kind ... [--expect-sha256]` | this phase | Phases 40-41 consume receipts only after validation |
| Missing `private/` = traceback or opaque errno | single documented refusal token | this phase | callers can tell "local-only evidence missing" from real failure |

**Deprecated/outdated:** none.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Exempting `tests/inventory/ci.txt` from the live-equals-supplement guard is acceptable to the owner (reversible verification-internal decision) | Owner-pin trap | If owner wants the strict guard kept, the only alternative is invalidating the Phase 35 receipt chain; plan would need an owner decision. Evidence for safety was read from code (VERIFIED), the acceptability judgment is the assumption |
| A2 | Exit code 2 plus token `private-evidence-missing` is the "documented result" (no distinct exit code) | Fresh-clone matrix | If a distinct code (e.g. 3) is wanted, one constant changes |
| A3 | `phase36_profile.py` need not be edited; leaving it untouched is safe | Anti-patterns | Low; only matters if someone edits it |
| A4 | Phase 12-15 fast-selector helpers are insensitive to extra `ci.txt` rows beyond the specific control rows cited | Pitfall 8 | Fast helper fails after edit; mitigated by running them in validation |
| A5 | CI hosted runners provide a python3 new enough for the modules (already required and exercised by `find_package(Python3 3.8 REQUIRED)` in the ci lane and by the ARM lane command) | Standard Stack | Tests using `str.removeprefix`/`Path.is_relative_to` (3.9+) only inside functions the unit tests do not call; new code should avoid 3.10+ runtime syntax outside `from __future__ import annotations` contexts |
| A6 | `stale-driver` for fast receipts (current-driver equality) is the right freshness rule for later consumers | Pattern 3 | If consumers want to accept receipts from earlier drivers, make it a flag; low cost |

## Open Questions (RESOLVED)

1. **(RESOLVED: yes, recurse and validate the nested file as kind `lane`; decided at planning, 2026-12-05) Should the arm `validate` recurse into the cost receipt's `lane_receipt`?**
   - Known: cost `retained_reports.*.lane_receipt` records path, sha256, size of a lane-kind receipt that exists beside `cost.json`.
   - Unclear: whether Phase 41 consumes cost and lane separately.
   - Recommendation: hash-check the nested file always; additionally validate it as kind `lane` (cheap, same code path).
2. **(RESOLVED: out of scope, recorded in docs/verification.md with the observed refusal codes `unsafe-input-path`/`unsafe-output-directory`, none creating `private/` or tracebacking; phase36_profile.py hard-codes private roots but is receipt-bound and not consumed by phases 40-41 gates; decided at planning, 2026-12-05) Do phase35/phase36 validators need the fresh-clone result?**
   - They take explicit receipt path arguments, so a fresh clone yields an argparse/path refusal, not a crash or false pass. Recommendation: document as out of scope; do not edit `phase35_benchmark.py` (receipt-bound).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| python3 | all new tests/controls | yes | 3.15.2 (local) | none needed (already required by ci lane) |
| cmake / ctest | registration, workflow | yes | 4.4.3 | - |
| ninja | `ci` preset build | yes | 1.13.2 | - |
| git | fresh-clone probes, hygiene | yes | 2.41.0 | - |
| act / docker | optional local CI replay | yes | `/opt/homebrew/bin/act`, `/usr/local/bin/docker` present | not needed: no workflow file changes |
| `private/` evidence | only local fast/measure routes (NOT the new tests) | present locally | - | tests are hermetic |

**Missing dependencies with no fallback:** none.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Python `unittest` (stdlib) driven by CTest; CMake script/Python controls |
| Config file | none; registrations in `tests/gates.cmake`/`tests/ci_gates.cmake`, `tests/inventory/ci.txt` |
| Quick run command | `cd tests/gates && python3 -B -m unittest test_phase37_arm test_phase37_compare test_phase37_receipts test_phase37_fresh_clone` (about 1 s) |
| Full suite command | `cmake --workflow --preset ci` (required before the PR) |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| GATE-01 | Existing 20 tests run under CTest; rows in ci.txt | unit via ctest | `ctest --test-dir build/ci -R '^gates\.phase37\.(arm\|compare)\.unit$' --output-on-failure` | registered in Wave: ci.txt/gates.cmake |
| GATE-01 | Deliberately broken gate fails | control | `ctest --test-dir build/ci -R '^gates\.python\.(nc\|pos)\.'` | Wave 0: `python_gate_controls.py` |
| GATE-01 | Dropped/extra registration fails lane | existing | `cmake --preset ci` (configure compare) and `ctest --preset ci-post` | exists |
| GATE-02 | validate accepts good fast/lane/cost | unit | `python3 -B -m unittest test_phase37_receipts` (in `tests/gates`) | Wave 0: `test_phase37_receipts.py` |
| GATE-02 | rejects malformed / stale-digest / wrong-schema (+ not-passing, ceiling, digest-pin) | unit negatives | same | Wave 0 |
| GATE-02 | broken validator caught | control | `gates.python.nc.broken_validate` | Wave 0 |
| GATE-03 | each dependent command refuses with token, no traceback, no side effects | unit (subprocess, temp tree) | `python3 -B -m unittest test_phase37_fresh_clone` | Wave 0: `test_phase37_fresh_clone.py` |
| GATE-03 | complete fixture tree passes the guard (guard is not always-refuse) | unit | same | Wave 0 |
| GATE-03 | ci.txt drift passes preflight; CMakeLists drift still refuses | unit | `test_phase37_arm` (updated) | updated in place |

### Sampling Rate
- **Per task commit:** the quick unittest command above (cwd `tests/gates`), plus `python3 -B tests/gates/phase37_arm.py self-test` and `python3 -B tests/gates/phase37_arm.py preflight` (local, needs `private/`; must still print `preflight ok` after the ci.txt edit).
- **Per wave merge:** `cmake --preset ci && ctest --test-dir build/ci -R '^(gates|inventory|ci)\.' --output-on-failure`
- **Phase gate:** `cmake --workflow --preset ci` green (configure inventory compare, build, ctest with junit, post junit-vs-inventory), and `sh scripts/verify-phase37-fast.sh` green locally (proves the owner-pin change did not break the fast route; local-only, uses `private/`).

### Wave 0 Gaps
- [ ] `tests/gates/test_phase37_receipts.py` - GATE-02 matrix (synthetic receipt builders per kind)
- [ ] `tests/gates/test_phase37_fresh_clone.py` - GATE-03 CLI table over temp tree
- [ ] `tests/gates/python_gate_controls.py` - mutation controls (clean + 3 broken)
- [ ] Update `test_phase37_arm.py` widening guard/loop; add guard and ci.txt-drift tests; `test_phase37_compare.py` guard tests
- [ ] Order: write tests RED first (validate and guard absent), then implement; run the fresh-clone probe once manually in a `git clone --shared` before the PR as an independent check (the unit test is the repeatable form)

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | - |
| V3 Session Management | no | - |
| V4 Access Control | no | - |
| V5 Input Validation | yes | Strict JSON parse (reject NaN/Infinity, duplicate keys, non-object), size cap, schema/type checks, 64-hex digest regex, path containment for receipt-supplied paths |
| V6 Cryptography | no (digests are integrity checks, `hashlib.sha256` only; never hand-roll) | stdlib `hashlib` |
| V12 Files and Resources | yes | `lstat`/regular-file/non-symlink checks (existing `sha_file`), no writes by `validate`, no reads outside receipt dir / `build/` / `private/` |

### Known Threat Patterns for stdlib-Python gates

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Receipt-supplied path points at an arbitrary file (arbitrary read via hash check) | Information disclosure / Tampering | Resolve and require containment before hashing |
| Symlinked receipt or retained report | Tampering | Reject symlinks (existing `sha_file`) |
| Oversized or hostile JSON | DoS | Size cap (`MAX_REPORT_BYTES`) before parse |
| Gate passes silently on missing evidence | Repudiation (false pass) | Guard refuses with stable token; refused/not-passing receipts rejected |
| `private/` content leaking into public CI/commit | Information disclosure | Tests use synthetic temp trees only; hygiene lane scan; `/private/` stays gitignored; no test reads real `private/` |
| Test files containing home paths/emails | Information disclosure | Use `tempfile`; hygiene gate (`GBL_HY_HOME`) scans tracked and untracked files |

## Project Constraints (from CLAUDE.md / AGENTS.md)

- Verification: automate early; one canonical local command aligned with fast required CI path; each gate needs a meaningful negative control; missing/skipped checks must be visible; cheap deterministic checks before long suites; run canonical local workflow before waiting on hosted CI (`cmake --workflow --preset ci`; `act` optional and unnecessary since no workflow edits).
- No ROMs/BIOS/saves/credentials in source or public CI; `private/` is gitignored and must not be used by public CI or committed.
- Do not ask the owner to run commands the agent can run safely; keep owner/human gates only for judgment/authority.
- PR policy (memory): one PR per phase, auto-merge on green CI under the main ruleset; no bypass/settings/tags.
- Use Claude for OpenGSD runtime; model/effort routing lives in `.planning/config.json`.
- `.planning/bootstrap/` is dated research input; v12 scope note is `.planning/research/V12.0-MILESTONE-SCOPE.md` (states "Gate hardening first ... receipt `validate`; document and test fresh-clone skip behavior").

## Sources

### Primary (HIGH confidence; files read or commands run this session)
- `tests/gates/phase37_arm.py` (constants 25-60, source_identity 172-202, run_admitted 553-757, run_fast 760-824, run_lane 858-968, test_self 971-1071, measure_cost 1235-1505, owner preflight 1508-1571, main 1574-1620)
- `tests/gates/phase37_compare.py` (constants 30-64, owner_fingerprint 193-227, copy_supplements 251-274, load_authorities 308-336, reconstruct_pair 339-406, validate 2307-2333, main 2336-2376)
- `tests/gates/test_phase37_arm.py`, `tests/gates/test_phase37_compare.py` (full)
- `cmake/GblTests.cmake`, `cmake/InventoryCompare.cmake`, `cmake/ExpectFail.cmake`, `cmake/CiJobBudgets.cmake`
- `CMakeLists.txt` (lane selection 64-70, includes 706/920-927), `CMakePresets.json` (ci presets 12-19, 100-117, 242-248), `tests/core.cmake` (89-96, 430-460), `tests/gates.cmake`, `tests/ci_gates.cmake`, `tests/harness.cmake`
- `scripts/check-junit.sh`, `scripts/check-workflow.sh` (240-275), `scripts/verify-phase37-fast.sh`, `.github/workflows/ci.yml`, `.gitignore`, `scripts/hygiene.sh`
- Real receipts under `private/phase37-verified-improvement/evidence/` (fast.json, cost.json, cost-after.lane.json) read for key sets
- Executed: unittest run (20 OK), `phase37_arm.py preflight`/`self-test`, `cmp` of live vs supplement `ci.txt`, fresh `git clone --shared` probe of every dependent command
- `.planning/workstreams/arkanoid-gameplay-witness/{REQUIREMENTS,ROADMAP,STATE}.md`, `39-CONTEXT.md`, `.planning/research/V12.0-MILESTONE-SCOPE.md`, `AGENTS.md`, `.planning/config.json`

### Secondary / Tertiary
- None. No external web sources were needed; all claims are in-repo.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - existing stdlib/CMake mechanisms, all read and exercised
- Architecture: HIGH - registration path, inventory format, and presets read directly
- Pitfalls: HIGH for owner-pin drift, bytecode, workflow allow-list, fresh-clone defects (reproduced); MEDIUM for Pitfall 8 (selection-script insensitivity not fully traced)

**Research date:** 2026-12-05
**Valid until:** 2027-01-04 (stable in-repo infrastructure; invalidate if `OWNER_FILES`, presets, or `ci.yml` change)
