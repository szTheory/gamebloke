---
phase: 51-irq-trampoline
fixed_at: 2026-12-10T10:51:41Z
review_path: /Users/jon/projects/gamebloke/.planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 51: Code Review Fix Report

**Fixed at:** 2026-12-10T10:51:41Z
**Source review:** `/Users/jon/projects/gamebloke/.planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 5 (1 critical, 4 warnings; `fix_scope=critical_warning`)
- Fixed: 5
- Skipped: 0

## Fixed Issues

### CR-01: IRQ frame guard accepts spans that overwrite the reserved IWRAM tail

**Files modified:** `src/cpu.c`, `tests/cpu_test.c`
**Commit:** `f858b3e6`
**Applied fix:** Replaced the endpoint-region check with `gbl_cpu_hle_irq_frame_span_valid`, which validates the whole 24-byte span against the physical IWRAM offset (`frame_base & 0x7FFF`) and rejects any frame whose end exceeds the sentinel offset `0x7FF4`. Mirrors are covered because the mask collapses them to the same physical offset. Added `test_hle_irq_reserved_tail_guard` with `SP_irq` `0x03007FFC`, `0x03008000`, and mirror `0x03FFFFFC` (all refused with `hle-irq-stack-invalid`, zero cycles, flag word and handler pointer unchanged) plus the highest accepted frame top `0x03007FF4`.
**Status:** fixed: requires human verification (guard condition / logic)

### WR-01: Sentinel epilogue trusts a handler-controlled `SP_irq`

**Files modified:** `src/cpu.c`, `tests/cpu_test.c`
**Commit:** `f858b3e6`
**Applied fix:** The epilogue now validates the live `SP_irq` with `gbl_cpu_hle_irq_stack_word_valid` (4-aligned and in EWRAM/IWRAM) and re-validates the recorded frame span before planning any read, stopping with `GBL_CPU_STOP_HLE_IRQ_STACK_INVALID` on failure. The frame is read from the entry-recorded base, so a handler that moves SP cannot redirect the reads or the restored SP. Added `test_hle_irq_epilogue_stack_guard` for an unaligned SP and an I/O-region SP.
**Status:** fixed: requires human verification (state handling / logic)

### WR-02: Direct frame-pop return bypasses the sentinel epilogue

**Files modified:** `include/gamebloke/gamebloke.h`, `src/cpu.c`, `tests/cpu_test.c`, `tests/state_check.h`
**Commit:** `f858b3e6`
**Applied fix:** The entry unit now writes `GBL_HLE_IRQ_RETURN_SENTINEL` into the frame's LR slot and records the frame base and interrupted return address in new `gbl_cpu_state` fields (`irq_frame_base`, `irq_return_address`). The epilogue reads the frame from the recorded base, restores `LR_irq` from the recorded return address, and resumes at `irq_return_address - 4`. A handler that returns by directly popping the entry frame (`LDMFD sp!, {r0-r3,r12,pc}` and `^`) now lands on the sentinel. Added both direct forms to `test_hle_irq_return_forms` and extended the canonical CPU equality/direct-start predicate/digest to the new fields.
**Status:** fixed: requires human verification (state handling / logic)

### WR-03: Sentinel gate clears the CPU pipeline before preflight

**Files modified:** `src/cpu.c`
**Commit:** `1bff6ca3`
**Applied fix:** Removed the `pipeline[0].valid = false` / `pipeline[1].valid = false` writes from the sentinel gate. Refusals in `build_time_operations`, preflight, or trace preflight now leave the machine untouched; `asynchronous_irq` already skips the boundary sampler and the committed epilogue branch clears the pipeline.
**Status:** fixed: requires human verification (state ordering / logic)

### WR-04: Boot-state apply hardcodes IWRAM offsets instead of the pinned constants

**Files modified:** `src/machine.c`, `tests/gates/test_hle_parity.py`
**Commit:** `cf287640`
**Applied fix:** Added `gbl_machine_clear_iwram_word`, which derives the IWRAM offset from an absolute `0x03000000`-based address, and call it with `GBL_HLE_BOOT_FLAG_WORD_ADDRESS` and `GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS`. Extended the HLE parity gate with `check_machine_boot_state`, which requires both constants to be used by the clear and rejects hardcoded IWRAM tail indices, with negative controls.
**Status:** fixed

## Skipped Issues

None.

## Verification

Verification ran in the isolated review-fix worktree
(`.claude/worktrees/rf-51-72034-1796898926`, temp branch `gsd-reviewfix/51-72034`),
not the main checkout.

**Focused tests (all pass):**
- `cpu_test hle.irq` — 52/52 TAP assertions (includes the new reserved-tail, epilogue-stack, and direct frame-pop cases)
- `cpu_test boot_state` — 17/17
- `cpu_test hle` — 95/95
- `cpu_test hle.determinism` and `hle.determinism.mutated` — pass
- All 59 `cpu_test` selector groups — pass
- `python3 -B -m unittest tests.gates.test_hle_parity` — 28/28 pass

**Canonical lane:** `cmake --workflow --preset ci` — 100% tests passed out of 1329
(1 expected skip: `signature.owner_local`; `diagnostics.*` skipped where the ARM
toolchain is absent). The first run failed `signature.tree` only because a local
`__pycache__/test_hle_parity.pyc` artifact was present from running the Python
gate directly; removing the artifact and re-running the lane passed cleanly.

**Constraints preserved:** no BIOS bytes or save access; owned synthetic content
only; `agb` v16 pins and the mask-0/no-BIOS path unchanged; the trampoline does
not acknowledge IF and does not write `0x03007FF8` (proved by the existing
must-not-effects test, which still passes).

---

_Fixed: 2026-12-10T10:51:41Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
