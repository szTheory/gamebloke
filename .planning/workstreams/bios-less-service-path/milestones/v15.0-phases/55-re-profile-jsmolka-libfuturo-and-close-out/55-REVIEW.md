---
phase: 55-re-profile-jsmolka-libfuturo-and-close-out
reviewed: 2026-12-10T22:05:00Z
depth: standard
files_reviewed: 31
files_reviewed_list:
  - .planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-REPROFILE.md
  - .planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-JSMOLKA.md
  - .planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-LIBFUTURO.md
  - .planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-CLOSE-OUT.md
  - examples/libfuturo-adapter/convert.h
  - examples/libfuturo-adapter/convert.c
  - examples/libfuturo-adapter/main.c
  - examples/libfuturo-adapter/CMakeLists.txt
  - tests/gates/libfuturo_rgb24_test.c
  - tests/gates/phase55_evidence.py
  - tests/gates/test_phase55_evidence.py
  - tests/gates/jsmolka_case.cmake
  - tests/gates/test_phase43_profile.py
  - tests/core.cmake
  - tests/ci_gates.cmake
  - tests/inventory/ci.txt
  - tests/inventory/asan.txt
  - tests/inventory/hygiene.txt
  - tests/inventory/diagnostics.txt
  - tests/inventory/diagnostics-arm.txt
  - tests/inventory/diagnostics-thumb.txt
  - docs/verification.md
  - docs/verify.md
  - docs/jsmolka-source-audit.md
  - docs/v15.0-evidence-ceiling.md
  - docs/evidence-contract.md
  - docs/profile-agb-hle.md
  - .gitignore
  - .planning/workstreams/bios-less-service-path/REQUIREMENTS.md
  - .planning/workstreams/bios-less-service-path/ROADMAP.md
  - .planning/workstreams/bios-less-service-path/STATE.md
findings:
  critical: 0
  warning: 6
  info: 5
  total: 11
  necessity: 0
status: issues_found
---

# Phase 55: Code Review Report

**Reviewed:** 2026-12-10
**Depth:** standard
**Files Reviewed:** 31
**Status:** issues_found

## Summary

The core implementation is sound. I compiled `convert.c` with the project warning set
and ran the owned-synthetic known-answer test: all 11 vectors pass. I ran
`tests/gates/phase55_evidence.py` (exit 0) and `python3 -B -m unittest -v
test_phase55_evidence` (53 tests, OK). I verified the `profiles/agb.json` SHA-256,
`profile_version: 16`, id and schema, the empty `profiles/` diff over
`d8acaabf..3a3c4d74`, the absence of any v15 tag, the 1338/797/85 lane counts against
the inventories and hygiene label filter, and that the restored Phase 21 archive is
tracked and passes `--archive-preflight`.

No Critical defect was found in the conversion, the evidence gate, the CMake wiring,
or the inventory registration. The findings are a test-coverage gap (the blue channel
is never exercised), several stale or incomplete documentation claims left behind by
the Phase 55 additions, one tracked-file content violation introduced by the archive
restore, and minor dead-code/robustness nits. The `agb` v16 pin, the HLE-25
`blocking-human` state, and the no-tag/no-release/no-publication posture are all
consistent with the stated constraints.

## Warnings

### WR-01: Owned known-answer test never exercises a nonzero blue channel

**File:** `tests/gates/libfuturo_rgb24_test.c:163-170` (vectors), `docs/verification.md:1097`
**Issue:** Every vector uses red-only (`0x001f`, `0x0010`), green-only (`0x03e0`), or
black (`0x0000`); the row-1 vector is red/green/black and the bit-15 vector is red-only.
No test case produces a nonzero blue byte, so a blue-extraction bug (for example
`>> 11` instead of `>> 10`, or a dropped `dst[pixel*3 + 2]` write) would pass all 11
cases. `docs/verification.md` nevertheless says the test "pins the five-bit expansion
for each channel." That claim is false for blue.
**Fix:** Add a blue vector, e.g. `check_word(UINT16_C(0x7c00), 0x00u, 0x00u, 0xffu,
"BGR555 0x7c00 converts to 00 00 ff")`, and optionally a mixed vector such as
`0x7fff -> ff ff ff` to pin all three channels at once. Update the docs sentence if
the vector set changes.

### WR-02: Documented libfuturo local-run commands cannot run on a clean tree

**File:** `docs/verification.md:1104-1116`
**Issue:** The "Running it locally" block runs only
`sh scripts/check-installed-consumer.sh --archive-preflight`, then configures the
example with `-Dgamebloke_DIR="$PWD/build/lib/cmake/gamebloke"` and runs
`build/phase21-local/fixture/phase21-diagnostic.gba`. The `--archive-preflight` mode
exits immediately after `scripts/check-installed-consumer.cmake` prints
`phase21-archive: references verified` (`scripts/check-installed-consumer.sh:36-38`);
it neither installs the `GameblokeCoreApi` component nor generates the diagnostic
fixture (both happen only in the full script, lines 191-284). The phase plan itself
(`55-04-PLAN.md:115`) lists the missing `cmake --preset ci`,
`cmake --build build/ci --target gamebloke_core`, and
`cmake --install build/ci --prefix build --component GameblokeCoreApi` steps. As
written, the documented sequence fails at configure (`gameblokeConfig.cmake` absent)
and at run (fixture absent).
**Fix:** Add the three install/build steps and the fixture-generating command (run the
full `check-installed-consumer.sh` or document the generator) before the example
configure line, and note that `build/ci` must be configured for the final `ctest`.

### WR-03: STATE.md still reports the pre-fix measured rate

**File:** `.planning/workstreams/bios-less-service-path/STATE.md:97-100`
**Issue:** The open-gate note says "The measured rate is ~7 FPS against 59.7 Hz
(0.10-0.13x) on the patched Arkanoid fixture." Phase 55's own re-profile (HLE-27)
measured 20.370-23.855 guest FPS and a 0.3411-0.3994 real-time ratio on the same
fixture/profile (`55-REPROFILE.md:58-69`, `docs/verification.md:657-667`). The state
file is a Phase 55 deliverable and now carries a claim its own record contradicts by
roughly 3x.
**Fix:** Restate the line with the Phase 55 range (or point at `55-REPROFILE.md`) while
keeping "characterization-only, no target this milestone."

### WR-04: Phase 41 prose in docs/verification.md is stale after the Phase 55 re-profile

**File:** `docs/verification.md:642-644` and `docs/verification.md:675-679`
**Issue:** Two claims were true before Phase 55 and are now false:
1. "This table is the only place measured numbers are written into tracked
   documentation or code; the receipt holds them in the ignored tree." Phase 55 added
   the Post-fix re-profile table immediately below (lines 646-667) and the tracked
   `55-REPROFILE.md`, both carrying measured numbers.
2. "Re-profile the in-game workload. … Defer until a profile of this workload exists;
   … a re-profile needs a new harness and a window of several seconds." Phase 55
   performed exactly that re-profile with the existing `phase41_measure.py` /
   `phase43_profile.py` harnesses, so the deferral premise has lapsed.
**Fix:** Qualify the "only place" sentence to the Phase 41 dated characterization, and
remove or mark the "Re-profile the in-game workload" follow-on bullet as done (citing
`55-REPROFILE.md` and `docs/verification.md#dated-capture-phase-55`).

### WR-05: ROADMAP status table contradicts the Phase 55 completion state

**File:** `.planning/workstreams/bios-less-service-path/ROADMAP.md:186`
**Issue:** The summary table lists `55. Re-profile, jsmolka, libfuturo, and Close-out |
6/6 | In Progress |` with an empty completion date, while the phase checklist marks
Phase 55 `[x] … (completed 2026-12-10)` (line 15), the phase body says "6/6 plans
executed", and `STATE.md` says "Phase 55 … — COMPLETE" and counts 5/6 completed
phases. Two of the three records disagree.
**Fix:** Set the Phase 55 row to `Complete | 2026-12-10` (Phase 54 stays `In Progress`
because HLE-25 is open).

### WR-06: Restored Phase 21 archive carries an absolute `/private/` path

**File:** `.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/21-VERIFICATION.md:86`
**Issue:** The archive restored by Phase 55 (`ba415d9a`, 20 tracked files) records
"external source, build, and working directories under `/private/var/.../gamebloke-phase21-*`".
That is an absolute `/private/` path in a tracked file, which the review constraints
for this phase forbid. The phase55 gate's own `FORBIDDEN_PATTERNS` includes
`/private/`, but it only scans the three lane records, not the restored archive, so the
gate stays green on it.
**Fix:** Sanitize the archive line to a relative or placeholder form (for example
`<tmpdir>/gamebloke-phase21-*`), or extend `phase55_evidence.py`/the archive preflight
to reject `/private/` and `/Users/` in the restored archive. Do not relax the gate.

## Info

### IN-01: `_common_lane_findings` takes an unused `header` parameter

**File:** `tests/gates/phase55_evidence.py:355-361`
**Issue:** `header: Dict[str, str]` is accepted by `_common_lane_findings` and passed
by all three callers, but never read. It is dead surface area in a security-relevant
gate.
**Fix:** Drop the parameter and update the three call sites, or use it for a check
(for example verifying the lane's own `schema` value in one place).

### IN-02: Unused `<errno.h>` include in the adapter

**File:** `examples/libfuturo-adapter/main.c:10`
**Issue:** `errno` is never referenced; the include is dead.
**Fix:** Remove `#include <errno.h>`.

### IN-03: Tautological runtime geometry checks in the adapter

**File:** `examples/libfuturo-adapter/main.c:252-254`
**Issue:** `(size_t)GBL_RGB24_STRIDE != 720u` and
`(size_t)GBL_RGB24_BYTES != (size_t)GBL_RGB24_STRIDE * 160u` compare macros defined
in `convert.h` (720 and 115200) and are compile-time-false. Only the
`rgb24_extent != GBL_RGB24_BYTES` term can ever fail. The constant terms add noise to
a failure path and suggest a runtime invariant that is actually static.
**Fix:** Replace the constant comparisons with a `_Static_assert` in `convert.h` (or
the test) and keep only the runtime extent check in `main.c`.

### IN-04: `gbl_rgb24_from_bgr555` has no documented NULL contract

**File:** `examples/libfuturo-adapter/convert.c:15-19` and `convert.h:14-22`
**Issue:** The function dereferences `dst_extent` unconditionally (including on the
refusal path) and dereferences `src`/`dst` once the lengths pass. The header documents
lengths but says nothing about NULL pointers. Current callers always pass valid
pointers, so this is a documentation/robustness gap rather than a live bug.
**Fix:** Either state "src, dst and dst_extent must be non-NULL" in `convert.h`, or add
a `dst_extent != NULL` guard (and, if desired, NULL checks for `src`/`dst`) before the
writes.

### IN-05: The gate pins the jsmolka revision but only format-checks the libfuturo HEAD

**File:** `tests/gates/phase55_evidence.py:166-172, 194-204, 464-467`
**Issue:** `JSMOLKA_REQUIRED_VALUES` pins `revision` to
`a7113b67e63f83a9b321696ddd7042ccfad6c881`, but `LIBFUTURO_REQUIRED_VALUES` has no
`libfuturo_head` entry; the gate only requires 40 lowercase hex. The test suite
incidentally pins the exact string (`test_phase55_evidence.py:283-289`), so CI still
catches a drift, but the gate used standalone (its `main()`) would accept any valid
40-hex HEAD and any `archive_tip`. That asymmetry weakens the "pinned flat frontmatter"
promise in the module docstring.
**Fix:** Add `("libfuturo_head", "73bc051596985eb1532ed2398e24a49bbe1a9be6")` (and
optionally `archive_tip`) to `LIBFUTURO_REQUIRED_VALUES`, or document that only the
format is enforced for the external checkout.

---

_Reviewed: 2026-12-10_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
