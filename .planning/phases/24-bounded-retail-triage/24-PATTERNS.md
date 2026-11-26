# Phase 24: Bounded Retail Triage - Pattern Map

**Mapped:** 2026-11-26  
**Files analyzed:** 6 likely or conditional implementation files  
**Analogs found:** 6 / 6 likely or conditional files; no scene-specific semantic oracle exists

File names below are inferred from the phase scope. The local triage command is the only clearly implied new artifact; runner changes are conditional on the checkpoint choice. Every analog named here was confirmed tracked with `git ls-files`.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `scripts/verify-retail-triage-local.sh` (inferred new) | utility | batch / bounded request-response | `scripts/verify-libretro-local.sh`; `scripts/verify-phase11-baseline-triage.sh` | role-match |
| `tests/gates/retail_triage_preflight.cmake` (possible new synthetic-only gate) | test | batch / request-response | `tests/gates/diagnostic_admission.cmake` | role-match |
| `runner/main.c` (conditional) | controller / CLI | request-response | existing runner CLI and input-script handling | exact for CLI flow; no scene oracle |
| `runner/run.c` (conditional) | service | bounded request-response | `gbl_runner_execute` | exact for bounded execution and status separation |
| `runner/run.h` (conditional) | model / internal contract | request-response | `gbl_runner_options` and `gbl_runner_result` | exact for runner data contract |
| `runner/result.c` (conditional) | utility / serializer | transform | `gbl_runner_write_json` | exact for runner result serialization; partial for retail receipt |

## Pattern Assignments

### `scripts/verify-retail-triage-local.sh` (utility, batch / bounded request-response)

**Analogs:** `scripts/verify-libretro-local.sh` and `scripts/verify-phase11-baseline-triage.sh`.

Use the local-only guard, rooted paths, bounded build artifacts, explicit ignored-storage check, and digest comparison from `verify-libretro-local.sh` (lines 3-15, 39-58, 64-68, 195-199):

```bash
if [[ -n "${CI:-}" ]]; then
  printf '%s\n' 'verify-libretro-local: refused because CI is set' >&2
  exit 2
fi

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
build_dir="$source_dir/build/libretro-local"
```

```bash
check_digest() {
  local file="$1" expected="$2" actual
  actual=$("$cmake_bin" -E sha256sum "$file" | awk '{print $1}')
  if [[ "$actual" != "$expected" ]]; then
    printf 'verify-libretro-local: digest mismatch for %s: %s\n' "$file" "$actual" >&2
    return 1
  fi
}

if ! git -C "$source_dir" check-ignore -q "$candidate"; then
  ... fail closed ...
fi
```

Use `verify-phase11-baseline-triage.sh` (lines 276-303) for cache reuse only when all evidence bindings still match, and record the actual build/input identities beside the result. Its receipt reuse checks bind repository root, build directory, revision, and result files before reuse. Adapt that pattern to title/revision, candidate digest and source, core artifact digest/build revision, profile, input timeline, bound, and result identity. Do not copy its detached-worktree or baseline-specific fields.

The existing local script builds generated diagnostic fixtures and runs Libretro. Keep the retail path local and owner-authorized; do not copy fixture-manifest admission or public-CI execution for retail files. Public output should contain sanitized classifications only, with private receipt details kept under ignored storage.

### `tests/gates/retail_triage_preflight.cmake` (possible synthetic-only test, batch)

**Analog:** `tests/gates/diagnostic_admission.cmake` (lines 93-132).

Reuse its JSON-field assertions for exact result identity, guest progress, and cycle/budget bounds:

```cmake
string(JSON ran GET "${doc}" fixture ran)
string(JSON cycles GET "${doc}" time cycles)
string(JSON budget GET "${doc}" time budget_cycles)
if(NOT ran OR NOT budget STREQUAL "${cycle_budget}" OR
   cycles LESS 1 OR cycles GREATER budget)
  message(FATAL_ERROR "diagnostics-case: admitted-semantics-identity-progress-mismatch")
endif()
```

For admission negative controls, require a refusal/missing classification, `fixture.ran == false`, and the runner's pre-run termination/postcondition. Use temporary synthetic metadata or absent/changed paths; never require retail bytes in this test or CI. The analog's manifest and generated diagnostic fixture admission is specific to its reviewed fixtures.

### Conditional runner checkpoint seam (`runner/main.c`, `runner/run.c`, `runner/run.h`, `runner/result.c`)

**Analogs:** existing runner CLI, `gbl_runner_execute`, and `gbl_runner_write_json`.

`runner/main.c` (lines 396-545 and 830-865) already bounds and validates timed input scripts before `gbl_runner_execute`, and emits one structured result. Follow its imports and ownership boundary: standard/POSIX headers, then `gamebloke/gamebloke.h` and internal `run.h`; keep any observer internal as CONTEXT/RESEARCH require the public C API to stay unchanged.

`runner/run.h` (lines 43-50, 182-229) defines the useful existing fields: timed input, status/reason/refusal and postcondition, `ran`, ROM and input digests, `cycles`, `budget_cycles`, observations, and termination. `runner/run.c` (lines 1061-1203 and 1319-1446) validates before ROM execution, initializes termination as `not-started`, and reports refusal/host/guest outcomes separately. Preserve those distinctions; an outer watchdog is not the guest cycle-budget result.

`runner/result.c` (lines 1739-1900) serializes the `gamebloke.result/1` document, status vocabulary, ROM/input identity, guest time, and machine observations. Extend this internal result path only if the chosen checkpoint needs a new machine-readable observation. Current runner output can establish machine progress and raw frame data, but has no Mario Kart, WarioWare, or Hamtaro scene oracle. Do not treat `PASS`, a frame hash, a timeout, or another emulator's report as confirmation of a Gamebloke scene.

**Imports pattern** from `runner/run.c` (lines 1-9):

```c
#include "run.h"

#include <errno.h>
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>

#include "sha256.h"
#include "audio_internal.h"
```

Prefer a private sidecar receipt for source/permitted-use and build identity over adding title rights claims to the public runner schema. If no objective semantic signal exists, explicitly record the checkpoint as unavailable or keep a private visual observation separate from machine status.

## Shared Patterns

### Admission and refusal

**Sources:** `runner/run.c` lines 1104-1203; `tests/gates/diagnostic_admission.cmake` lines 93-132.  
**Apply to:** preflight and negative-control cases.

Validate path/extent, image identity, build, profile, and timeline before starting the guest. Assert the runner stayed unstarted on missing or changed bindings. Keep `MISSING`, `REFUSED`, `SKIPPED`, `TIMEOUT`, `GUEST_STOP`, and `HARNESS_FAIL` distinct.

### Evidence binding and privacy

**Sources:** `scripts/verify-phase11-baseline-triage.sh` lines 276-303; `scripts/verify-libretro-local.sh` lines 64-68 and 195-199.  
**Apply to:** local receipt creation and reuse.

Bind each private receipt to its actual inputs and invalidate it when any binding changes. Keep receipts, images, saves, captures, and identifying source/path details ignored and local. A digest proves identity only; it does not establish rights.

### Repeatability and scene claims

**Sources:** `runner/run.h` lines 233-247; `runner/result.c` lines 1739-1900.  
**Apply to:** every bounded probe.

Use a fresh invocation and the same cycle-zero input schedule for every bound. Record observed guest cycles separately from the requested bound and host watchdog. Use raw video/audio digests only as repeatability evidence. Record the nearest confirmed semantic checkpoint separately; do not infer its cause from a matching timeout or status.

## No Analog Found

| File / Behavior | Role | Data Flow | Reason |
|---|---|---|---|
| Retail-scene semantic oracle for Mario Kart, WarioWare, or Hamtaro | utility / observation | transform | No tracked code recognizes these game scenes. Current runner observations are machine-level and raw-output oriented. Planner must choose an objective supported signal or make the unsupported observation explicit. |
| Private retail source/permitted-use receipt schema | model | transform | Existing receipt patterns bind software/build/test evidence, but no tracked schema captures owner-authorized retail source and permitted use. Keep this private; do not add retail rows to public fixture manifests. |

## Metadata

**Analog search scope:** `runner/`, `scripts/`, `tests/gates/`, `src/`  
**Files scanned:** 8 tracked source analogs in the focused search  
**Pattern extraction date:** 2026-11-26
