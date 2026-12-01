# Phase 26: Isolated RetroArch Setup and First-Use Guide - Pattern Map

**Mapped:** 2026-12-01  
**Files analyzed:** 5 likely files (paths inferred from CONTEXT.md)  
**Analogs found:** 5 / 5 role matches; no direct RetroArch analog exists

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `scripts/prepare-retroarch.py` (new) | utility | file-I/O, transform | `scripts/verify-retail-triage-local.py` | role-match |
| `tests/retroarch_preflight_test.py` (new) | test | file-I/O, request-response | `tests/retail_triage_local_test.py` | role-match |
| `tests/core.cmake` (modified) | config | request-response | `tests/core.cmake` Libretro package registration | exact wiring pattern |
| `tests/inventory/ci.txt` (modified) | config | batch | existing sorted Libretro entry | exact format pattern |
| `docs/retroarch-first-use.md` (new) | documentation | request-response | `docs/core-api-v1.md`, `docs/retail-triage.md` | role-match |

These filenames are planning suggestions inferred from the phase scope. Keep the test in the CI inventory and the helper under `scripts/`; the guide can use the project’s existing `docs/` convention.

## Pattern Assignments

### `scripts/prepare-retroarch.py` (utility, file-I/O + transform)

**Analog:** `scripts/verify-retail-triage-local.py` (tracked source)

**Imports and CLI shape** (lines 11-25, excerpt):

```python
import argparse
import os
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any
```

**Path refusal pattern** (lines 195-240, excerpt):

```python
def _contained_path(
    root: Path,
    raw: str,
    *,
    must_exist: bool,
    kind: str,
    ignored: bool = True,
) -> Path:
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        raise RetailError("storage-boundary")
    relative = PurePosixPath(raw)
    if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
        raise RetailError("storage-boundary")
    # lstat every existing component and reject symlinks before resolve().
    ...
    resolved = path.resolve(strict=must_exist)
    resolved.relative_to(root.resolve(strict=True))
```

**CLI preflight/result pattern** (lines 2515-2530, 2567-2571): parse arguments with `argparse`, validate paths before work, then emit a stable status and nonzero refusal code. The helper should follow that refusal-first shape, but use concise RetroArch-specific reasons and print “prepared; not run.” Build an argv list and render it with `shlex.join()` for display only; the analog does not provide shell quoting.

**Apply:** validate the installed core and info directory as read-only inputs, reject non-empty or symlinked task roots and escaping write paths, write config only below the task root, and never execute the rendered command. Derive the suffix from the supported host and Phase 25 layout; an override must resolve to the same module.

**Do not copy:** this analog’s Phase 24 owner-ROM enrollment, private storage, game-specific validation, CI refusal, runner execution, or receipts. Phase 26 uses synthetic content-free test stand-ins and a local generated diagnostic only for user preparation.

### `tests/retroarch_preflight_test.py` (test, file-I/O + request-response)

**Analog:** `tests/retail_triage_local_test.py` (tracked source)

**Refusal and no-side-effect pattern** (lines 296-315):

```python
sentinel = workspace / "runner-started"
with self.assertRaises(retail.RetailError) as caught:
    retail._test_run_case(..., spawn_sentinel=sentinel)
self.assertEqual(caught.exception.code, expected_code)
self.assertFalse(sentinel.exists(), "refused input touched the runner sentinel")
```

**Symlink negative control** (lines 371-378): create a symlinked output alias in the generated workspace, mutate the test input to select it, then assert refusal. Keep tests in temporary roots; use fake module/info files, a synthetic `.gba` stand-in, and a fake executable marker to prove no RetroArch process was called. Add positive config/command assertions and the specified wrong-module, wrong-content/extension, containment, symlink, and external sentinel controls.

The larger analog also contains guest-running cases; do not reuse those paths. Phase 26 preflight must remain content-free and must not start RetroArch.

### `tests/core.cmake` and `tests/inventory/ci.txt` (config, request-response + batch)

**Analog:** current CI-only Libretro package preflight registration in `tests/core.cmake` (lines 89-98):

```cmake
if(GBL_LANE STREQUAL "ci")
  gbl_add_test(
    NAME libretro.package.layout
    LABELS gate integration libretro
    COMMAND "${CMAKE_COMMAND}"
      "-DBIN=${CMAKE_BINARY_DIR}" "-DCONFIG=$<CONFIG>"
      "-DBUILD_MODULE=$<TARGET_FILE:gamebloke_libretro>"
      "-DMETADATA_SOURCE=${CMAKE_SOURCE_DIR}/adapters/libretro/gamebloke_libretro.info"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/libretro_package.cmake")
endif()
```

The matching sorted inventory line is `libretro.package.layout gate,integration,libretro` at `tests/inventory/ci.txt:1020`. Register the new test with `gbl_add_test` in the CI lane and add its alphabetically placed `<name> <sorted-labels>` row. Configure-time inventory comparison makes the source registration and manifest one change.

**Installed-layout analog:** `tests/gates/libretro_package.cmake` lines 62-70 selects `.so` on Linux and `.dylib` on Darwin before validating the package. Preserve the Phase 25 relative paths (`lib/libretro/` and `share/libretro/info/`); do not probe the user's RetroArch installation or write into it.

### `docs/retroarch-first-use.md` (documentation, request-response)

**Analog:** `docs/core-api-v1.md` (lines 18-23) shows a component install as a short command, then `docs/retail-triage.md` (lines 37-57) shows a local workflow ordered as build, preflight, command, then a precise statement of what preflight establishes.

```sh
cmake --install build/ci --prefix /tmp/gamebloke-install \
  --component GameblokeCoreApi
```

Use that structure for the `GameblokeLibretro` component, followed by local diagnostic generation and isolated command preparation. State the supported Linux x86_64/macOS arm64 matrix, that the command is prepared but not run, that saves and save states are unsupported, and that Phase 24.1 PCM evidence is not RetroArch audio or audible-correctness evidence. Preserve application discovery and visible presentation as Phase 27’s owner-gated step.

## Shared Patterns

### Refusal-first path handling

**Source:** `scripts/verify-retail-triage-local.py:195-240`  
**Apply to:** helper validation and every config/output path.

Reject `..`, absolute values where a task-root-relative path is required, and symlinks before canonical containment checks. Recheck resolved write paths under the task root before creation. Use project-specific short refusal codes; do not copy the Phase 24 private-ROM policy.

### Content-free CTest wiring

**Source:** `tests/core.cmake:89-98`, `tests/inventory/ci.txt:1020`, `cmake/GblTests.cmake:13-75`  
**Apply to:** preflight registration and inventory.

Use `gbl_add_test` at top-level include scope, assign sorted labels, and keep the inventory row sorted. The preflight must inspect its own generated config and captured command, not launch RetroArch. Repository searches found no existing CMake Python interpreter discovery convention; avoid silently adding a new unconditional configure dependency.

### Guide scope boundaries

**Source:** `docs/retail-triage.md:37-57`, `docs/core-api-v1.md:16-28`  
**Apply to:** the install-to-preparation walkthrough.

Keep commands copyable, put the component install before use, and make claims match observed checks. Separate Phase 26 preparation evidence from Phase 27 application presentation.

## No Direct Analog

| File or behavior | Reason |
|---|---|
| RetroArch config generation and displayed direct-launch command | No existing RetroArch config writer or shell-command renderer is present; use phase research for `shlex.join()` and writable-setting choices. |
| RetroArch runtime discovery/audio/presentation | Explicitly out of scope for Phase 26; remains the Phase 27 owner-gated check. |

## Metadata

**Analog search scope:** tracked `scripts/`, `tests/`, `cmake/`, `docs/`, and top-level CMake test registration. All named analogs were confirmed with `git ls-files`. No RetroArch application, local ROM, or BIOS content was inspected or run.
