# Pitfalls Research — v15.0 First Visible Session

**Domain:** Adding a bounded BIOS HLE batch (IRQ trampoline, `VBlankIntrWait`/`IntrWait`, `Halt`, `CpuFastSet`) and a human-visible RetroArch session to an existing deterministic GBA emulator.
**Researched:** 2026-12-09
**Confidence:** HIGH for the existing code paths and the cited GBATEK / GBA BIOS Reference semantics; MEDIUM for the recommended trampoline and wait-state design (project-selected choices); LOW for any hardware-equivalence claim. Nothing here is hardware qualification.

This file complements the parallel `FEATURES.md` (service semantics) and `ARCHITECTURE.md` (integration shape). It does not restate their tables. Where the two disagree, this file names the conflict and the resolution.

## How to read this file

| Tag | Meaning |
| --- | --- |
| `[F]` | Source-verified fact read this session (repository code, GBATEK, GBA BIOS Reference, ARM7TDMI behaviour). |
| `[I]` | Inference or design judgement from the facts. |
| `[R]` | Recommendation for the planner/requirements writer. |
| `[U]` | Unknown; must be tested or left open. |
| `[O]` | Owner decision or owner-only evidence. |

Phase names below are **proposed** v15.0 phases. Numbers are provisional (the v14.0 lineage ended at Phase 49, so these start at 50); the roadmap writer may merge or split them. Each pitfall names the phase that must prevent it.

| Proposed phase | Scope |
| --- | --- |
| **P50 — Contract, registry, profile, HLE boot state** | Registry schema, per-service pins, `agb-hle` v2, runner provider parser, `MASK_ALL`, BIOS stack/flag boot state, negative controls. No service behaviour. |
| **P51 — IRQ trampoline** | Async HLE IRQ entry, IRQ stack frame, handler pointer validation, sentinel return, SPSR/CPSR restore, observation/trace, mask-0 control. |
| **P52 — Halt and IntrWait/VBlankIntrWait** | Per-service planner, Halt power-state mapping, flag-word wait state that lets the handler run, IME/CPSR semantics, wait accounting. |
| **P53 — CpuFastSet and integration/evidence** | CpuFastSet plan/execute, per-service behaviour tests, runner/result/profile/evidence manifest/CI, owned synthetic ROMs. |
| **P54 — Visible session and Golden Sun replay** | Libretro core option, mask re-apply on reset, fresh-frame observation, input-response lane, owner RetroArch session, local Golden Sun replay. |
| **P55 — Re-profile, jsmolka, libfuturo, close-out** | Characterization re-profile, jsmolka pass counts, libfuturo shim, evidence ceiling, docs, audit. |

## Headline findings

1. **The dispatch hardcodes the CpuSet planner for every registered service.** `gbl_cpu_dispatch_swi` calls `gbl_cpu_hle_plan_cpuset` whenever any registered SWI matches (`src/cpu.c:2636-2649`). Adding `CpuFastSet` (or any second service) without a per-service planner runs CpuSet count/bit-26/r3 semantics on the wrong service. This is the first code change, not a detail. `[F]`
2. **The IRQ trampoline must not acknowledge `IF` and must not write `0x03007FF8`.** The BIOS dispatcher saves `{r0-r3,r12,lr}`, loads the handler pointer, and branches; the *user handler* acknowledges `IF` and ORs the serviced bits into `0x03007FF8`. The parallel `ARCHITECTURE.md` draft proposes the opposite (write `IF & IE` to `0x03007FF8` and ack `IF` in the trampoline). Follow GBATEK and the GBA BIOS Reference; resolve this before planning. `[F]`
3. **`IntrWait` waits on the 16-bit `0x03007FF8` flag word, not on `IF & IE`, and the user IRQ handler must run during the wait.** The parallel `ARCHITECTURE.md` draft sets `CPSR.I = 1` during the wait and says the handler does not run. That skips the game's per-frame IRQ work (audio, DMA, input) and masks the flag-word contract. `[F]`
4. **Direct-start leaves `SP_irq = 0`.** The trampoline's push would write to `0xFFFFFFxx` and fault. A profile-level HLE boot state (`SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`) is required and must be labelled project-selected BIOS-boot emulation, not BIOS equivalence. `[F]`/`[I]`
5. **`CpuFastSet` is not `CpuSet`.** It counts 32-bit words, has no bit 26, rounds the count up to 8-word blocks (overshooting up to 7 words), aborts on count 0, preserves `r2` and CPSR, and leaves `r3` unspecified. Copying the CpuSet decode produces wrong memory and wrong registers. `[F]`
6. **The Libretro adapter cannot reach the HLE path today.** It never installs the HLE mask, has no core option, and `retro_reset` calls `gbl_machine_reset`, which clears the mask (`src/machine.c:5779`). A visible session needs the option, the install after load, and a re-apply after every reset. `[F]`
7. **A delivered frame is not a fresh valid frame.** The existing session report explicitly cannot distinguish stale pixels from a per-run complete capture (`docs/verification.md`, "Libretro session report"). The visible/input proof should use an owned synthetic ROM with a per-run capture observation; Golden Sun stays a local route replay, never a committed artifact. `[F]`/`[R]`

---

## Critical Pitfalls

### CP-1: One planner for all HLE services (CpuSet semantics leak into CpuFastSet and the wait services)

**What goes wrong:**
`gbl_cpu_dispatch_swi` selects `GBL_CPU_UNIT_HLE_SWI` for any registered service and then unconditionally calls `gbl_cpu_hle_plan_cpuset` (`src/cpu.c:2636-2649`). The unit carries one `gbl_hle_plan` shaped for CpuSet: `source`, `destination`, `count`, `unit_width`, `fill`. Adding `cpufastset`, `halt`, `intrwait`, or `vblankintrwait` without changing the dispatch runs the CpuSet planner on them. The guest sees wrong memory effects and wrong registers, and the failure can look like a game bug rather than an HLE bug.

**Why it happens:**
v14.0 deliberately shipped one service and a closed registry. The table macro `X(name, swi, mask_bit)` (`src/hle_services.h:12-14`) maps name to SWI and bit only; it carries no planner identity. It is tempting to add rows and assume the existing planner is generic.

**Consequences:**
- `CpuFastSet` runs with `count` interpreted in halfwords or words depending on bit 26, no 8-word rounding, `r3=0x170`, and `r0/r1` advanced by the CpuSet rule.
- `Halt` and `IntrWait` schedule a memory transfer from `r0` to `r1` instead of a power-state transition.
- A synthetic ROM can pass the CpuSet gate while the new service is untested, so the registry looks complete but is not.

**How to avoid:**
- Add an explicit operation tag to the plan (`cpuset`, `cpufastset`, `halt`, `intrwait`, `vblankintrwait`) and a per-service planner/executor dispatch. Keep the CpuSet planner and executor byte-identical.
- Make the registry table carry the operation kind (or a second macro row) so the parity gate can prove every registered name has a distinct handler.
- Require one owned synthetic ROM per service that asserts a service-specific observable (memory bytes for CpuFastSet, wake cycle/IF/IME for the wait services, power-state transition for Halt).
- Add a negative control: a registered SWI whose planner is deliberately missing must fail the gate, not fall through to CpuSet.

**Warning signs:**
- The only new test is "the ROM reaches the mailbox"; no per-service register/memory assertion.
- `CpuFastSet` tests pass with a count that is a multiple of 8 and an aligned source, hiding the decode difference.
- `Halt` runs but the trace shows no power-state transition.

**Phase to address:**
P50 (planner identity in the registry/contract), P52 and P53 (per-service implementation and tests).

---

### CP-2: The trampoline acknowledges `IF` and writes `0x03007FF8`

**What goes wrong:**
The trampoline is implemented as "read `IF & IE`, write it to `0x03007FF8`, write it to `0x04000202`, then jump to the handler." That is not what the BIOS does. The dispatcher at `0x128` saves registers, loads `[0x03007FFC]`, and branches; it never reads or clears `IF`, and it never touches `0x03007FF8`. The user handler owns both: it reads `IF` to decide what fired, writes `1` to the serviced `IF` bits, and ORs the same bits into `0x03007FF8` for `IntrWait`.

**Why it happens:**
The shortcut makes `VBlankIntrWait` "just work" even when the guest handler forgets the flag word, and it makes the synthetic tests easy. It looks like a harmless convenience.

**Consequences:**
- A handler that dispatches on `IF` sees nothing (already cleared) and does no per-frame work; the game may still advance but with missing audio/DMA/input updates.
- A handler that ORs its serviced bits into `0x03007FF8` is now double-counted or sees a value the BIOS never produced.
- `IntrWait` passes for the wrong reason; the same code will fail on a handler that relies on `IF` staying set until it acks.
- The project's own evidence becomes misleading: a synthetic ROM with a minimal handler proves the shortcut, not the contract.

**How to avoid:**
- Trampoline entry only: save `{r0-r3,r12,lr}` to the IRQ stack, set the handler return address, load `[0x03007FFC]`, switch to IRQ mode/ARM state, jump. No `IF` write, no `0x03007FF8` write.
- The synthetic IRQ ROM's handler must (a) read `IF`, (b) ack exactly the bits it services by writing `1` to `0x04000202`, and (c) OR those bits into `0x03007FF8`.
- Add two controls: a handler that acks `IF` but does not update `0x03007FF8` must leave `IntrWait` waiting (bounded timeout), and a handler that updates `0x03007FF8` but does not ack `IF` must retrigger (bounded) — both are guest bugs the model must not hide.
- Record the exact ack/flag-word writes in the trace or a machine-readable observation so the claim is checkable.

**Warning signs:**
- The trampoline code contains a write to `0x04000202` or `0x03007FF8`.
- `IntrWait` tests pass with a handler that only returns.
- The synthetic handler never reads `IF`.

**Phase to address:**
P51 (trampoline), P52 (wait completion).

---

### CP-3: `IntrWait`/`VBlankIntrWait` waits on `IF & IE`, or suppresses the IRQ handler during the wait

**What goes wrong:**
`IntrWait` is modelled as "halt until `IF & IE` is nonzero, then clear the requested `IF` bits and return," or as "set `CPSR.I = 1`, halt, and clear the flags on wake." Both skip the actual BIOS contract: the wait condition is the 16-bit flag word at `0x03007FF8`, which only the user IRQ handler updates; the handler must run while the SWI is waiting. `VBlankIntrWait` is `IntrWait(1, 1)`.

**Why it happens:**
The existing `gbl_cpu_wait_halted` already wakes on `IF & IE` (`src/cpu.c:4885-4930`), so reusing it directly is the path of least resistance. Forcing `CPSR.I = 1` also makes the wait deterministic and avoids re-entrancy. The parallel `ARCHITECTURE.md` draft recommends exactly this ("the IRQ is not taken during `IntrWait`; ... the user IRQ handler does not run during the wait").

**Consequences:**
- The game's VBlank handler never runs during `VBlankIntrWait`: audio DMA, per-frame state, input latching, and any work done in the handler are skipped. The game may appear to run but with wrong behaviour.
- A handler that acks `IF` but not `0x03007FF8` works under the shortcut and fails on hardware, so the evidence is inverted.
- Clearing `IF` in the wait consumes other interrupt sources the handler has not serviced.
- Golden Sun may advance a few frames and then diverge in a way that is hard to attribute.

**How to avoid:**
- Model `IntrWait` as a machine wait state at the SWI:
  - First entry: read `r0` (discard) and `r1` (mask, `& 0x3FFF`). Zero/invalid mask is a named terminal stop.
  - If `r0 != 0`, clear `flag_word & r1` in `0x03007FF8` (16-bit access).
  - If `r0 == 0` and `flag_word & r1 != 0`, clear those bits and return immediately (advance PC).
  - Otherwise force `IME = 1`, record `wait_flags`, set `HALTED`, and do **not** change `IE` or `CPSR.I`.
- On wake, let the normal boundary IRQ sampling run first. The trampoline runs the guest handler, which acks `IF` and updates `0x03007FF8`; the handler returns to the wait.
- Insert the wait-completion check **after** IRQ sampling/handler return and **before** decode: if `flag_word & r1 != 0`, clear those bits, clear the wait state, and continue; otherwise halt again.
- Preserve the caller's `CPSR.I`. If the caller had `I = 1`, the IRQ cannot be taken and the wait ends in the bounded timeout, matching the hardware hang rather than hiding it.
- Do not set `IE |= r1`. GBATEK says `IntrWait` force-sets `IME = 1`, not `IE`; the caller must have enabled the source.
- Test with a handler that increments a memory counter and ORs the flag word; assert the counter advanced and the wait returned in the expected frame window.

**Warning signs:**
- The implementation reads `IF` in the wait loop.
- The code sets `CPSR.I` for the wait or sets `IE`.
- The synthetic handler does not write `0x03007FF8`, yet the wait passes.
- The VBlank handler's side effects (audio/DMA counters) do not advance during the wait.

**Phase to address:**
P52 (wait state), P51 (trampoline it depends on).

---

### CP-4: No BIOS boot state, so the IRQ stack frame faults

**What goes wrong:**
The machine resets with every register bank zero (`src/machine.c:5843-5860`, profile `cpu_policy.register_bank_fill: 0`). Under direct-start the guest sets `SP_usr` itself, but nothing sets `SP_irq`. The BIOS boot routine sets `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`. If the HLE trampoline pushes `{r0-r3,r12,lr}` with `SP_irq = 0`, it writes to `0xFFFFFFE8..0xFFFFFFFC` (unmapped) and stops with a bus error. If the trampoline skips the push, the handler's own `PUSH` uses the invalid SP, and the interrupted `r0-r3/r12` are not preserved.

**Why it happens:**
The current profile is explicit that registers are zero-filled and the core is direct-start. The BIOS stack is a boot-ROM behaviour, and v14 did not need it because it never entered an IRQ handler.

**Consequences:**
- A synthetic IRQ ROM fails at the first handler entry, often reported as `BUS_ERROR` or `HARNESS_FAIL`, not as an HLE defect.
- A test that sets `SP_irq` in the guest passes and hides the missing boot state; Golden Sun may or may not set it.
- If the trampoline skips the register frame to avoid the stack, the handler clobbers the interrupted `r0-r3/r12`, causing subtle corruption.

**How to avoid:**
- Add an explicit `agb-hle` boot-state section (JSON and narrative): `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, and the `0x03007FFC` policy. Label it `project-selected` BIOS-boot emulation, not BIOS equivalence.
- Apply it exactly once, after reset and ROM load, when the HLE mask is installed. Do not apply it on a running machine. For the API and Libretro adapter, apply it after every reset.
- Keep the frame push: the BIOS saves `r0-r3,r12,lr` because those registers are shared with the interrupted mode. Restore them in the epilogue.
- Test the actual `SP_irq` value inside the handler and the interrupted registers after return; add a control with the boot state disabled that must fail visibly.

**Warning signs:**
- The trampoline reads `SP_irq` and gets `0`.
- The synthetic ROM sets `SP_irq` itself "to be safe."
- A handler that uses `r0-r3` returns with corrupted interrupted registers.
- The profile still says `register_fill: 0` with no HLE boot-state exception.

**Phase to address:**
P50 (profile/boot state), P51 (frame push/pop).

---

### CP-5: The trampoline return sentinel loses the interrupted address or faults on refill

**What goes wrong:**
The handler returns with `BX LR`, `POP {pc}`, or `SUBS PC, LR, #4`. To catch that return, the trampoline sets `LR_irq` to a sentinel address. Two common mistakes follow:
- The code overwrites `LR_irq` with the sentinel and later computes the resume address as `LR_irq - 4`; that resumes at the sentinel, not the interrupted instruction. The real return address must be saved elsewhere (the pushed frame) and restored in the epilogue.
- The sentinel is chosen outside the bus map. The handler's return branch schedules a refill at the sentinel; the refill executes before the top-of-loop sentinel check and faults with a bus error. A sentinel in readable IWRAM (for example a reserved BIOS-area address) lets the refill succeed and the next loop iteration intercept it.

**Why it happens:**
The BIOS's own `SUBS PC, LR, #4` makes it look as if `LR` still holds the return address after the handler. In the BIOS, `LR_irq` is set to `0x138` for the handler and the original return address is in the pushed frame; the epilogue pops it back into `LR` before `SUBS PC, LR, #4`. The HLE must mirror that order.

**Consequences:**
- The guest resumes at the sentinel or faults; the game stops at the first IRQ.
- A handler that returns with `SUBS PC, LR, #4` is not recognized unless the epilogue also accepts `sentinel - 4`.
- The failure appears as a fetch bus error, not as a trampoline bug.

**How to avoid:**
- Push the original `LR_irq` (the interrupted return address) onto the IRQ stack, then set `LR_irq` to the sentinel for the handler. The handler's `BX LR`/`POP {pc}` lands on the sentinel; the epilogue pops the original `LR`, restores CPSR from `SPSR_irq`, and sets `PC = LR - 4`.
- Choose a readable, word-aligned sentinel in the reserved IWRAM area (the BIOS debug/reserved bytes, not the sound pointer or the handler pointer). Gate the check on the IRQ HLE bit and the active trampoline state.
- Recognize `sentinel` and `sentinel - 4`; test `BX LR`, `POP {pc}`, `LDMFD sp!, {...,pc}`, and `SUBS PC, LR, #4` handlers.
- Add a mask-0 control that proves the sentinel check never runs without the IRQ HLE bit.

**Warning signs:**
- The resume address is computed from the sentinel value.
- The sentinel is outside the bus map or not word-aligned.
- Only `BX LR` is tested.
- A handler that returns with `SUBS PC, LR, #4` stops at `sentinel - 4`.

**Phase to address:**
P51.

---

### CP-6: The handler pointer is zero, in the BIOS region, unaligned, or treated as Thumb

**What goes wrong:**
The trampoline loads `[0x03007FFC]` and jumps. Under direct-start that word is zero until the game installs a handler. The real BIOS installs a *BIOS ROM address* as a default, so an early IRQ jumps into the BIOS; Gamebloke has no BIOS, so the same jump fetches from the BIOS region and bus-errors. A pointer into the BIOS/unused region (`0x00000000-0x01FFFFFF`) or an unaligned pointer has the same effect. A pointer with bit 0 set is sometimes "helpfully" treated as Thumb; the ARM7TDMI `LDR PC` ignores bits 1:0 and enters ARM state, so honouring bit 0 diverges.

**Why it happens:**
The default handler is invisible in the normal path because games install one before enabling IRQs. The Thumb-bit behaviour is a common emulator convenience.

**Consequences:**
- An early IRQ (or a buggy game) stops with a bus error instead of a named HLE stop.
- A Thumb pointer executes ARM garbage.
- The evidence cannot distinguish "no handler installed" from "handler executed".

**How to avoid:**
- Validate the pointer before jumping: word-align it, force ARM state, and require a fetchable region (EWRAM, IWRAM, or ROM). Zero, BIOS/unused, IO, and unmapped pointers become a named terminal HLE stop with a distinct reason.
- Document the `0x03007FFC` initial policy in the profile: under direct-start HLE it is zero and "no handler installed" is a named stop, not a jump to `0x0`.
- Test zero, a BIOS-region pointer, an unaligned pointer, a ROM handler, an IWRAM handler, and a Thumb-bit-set pointer.
- Do not emulate the BIOS's default handler pointer; it is a BIOS ROM address and would require BIOS bytes.

**Warning signs:**
- The code jumps to `[0x03007FFC]` without a zero/region check.
- A pointer with bit 0 set switches to Thumb.
- The failure is a fetch bus error rather than a named stop.

**Phase to address:**
P51.

---

### CP-7: `CpuFastSet` reuses the CpuSet decode (count units, bit 26, rounding, register effects)

**What goes wrong:**
The CpuSet planner reads `count = control & 0x001FFFFF`, `fill = bit 24`, `width32 = bit 26` (`src/cpu.c:2554-2560`). `CpuFastSet` has no bit 26 (always 32-bit), counts 32-bit words, and rounds the count up to a multiple of 8 words. Reusing the planner means a `CpuFastSet` call with bit 26 clear runs as a 16-bit transfer with no rounding, and a call with bit 26 set is treated as a CpuSet 32-bit transfer with the wrong count semantics. The CpuSet register effects (`r3=0x170`, `r2`/flags preserved, `r0/r1` advanced only for 32-bit) are also wrong for `CpuFastSet` (`r2` preserved, `r3` unspecified, `r0/r1` advanced to the rounded end).

**Why it happens:**
The two services look like the same function with a different SWI number, and the existing planner/executor are right there.

**Consequences:**
- The destination is filled/copied with the wrong unit size and the wrong length; a game's tile or palette copy is silently wrong.
- A count that is not a multiple of 8 does not overshoot, so the game's expectation of a padded 8-word block is violated.
- `r3` is set to `0x170` where hardware leaves garbage; a game that uses `r3` after the call may behave differently.
- The CpuSet tests still pass, so the regression is invisible.

**How to avoid:**
- Give `CpuFastSet` its own plan fields: `word_count`, `rounded_count`, `fill`, `source`, `destination`, and a `service` tag.
- Decode: `count = control & 0x001FFFFF`; `fill = bit 24`; ignore bit 26; `rounded = (count + 7) & ~7`; zero count aborts with nothing written.
- Use the rounded count for the transfer, the cycle charge, the guard span, and the `r0/r1` advance.
- Register effects: advance `r0/r1` to the rounded end (or document a project-selected fill-mode `r0` choice); preserve `r2` and CPSR; do not set `r3=0x170` (leave it project-selected/unspecified). Do not copy CpuSet's Z-flag effects.
- Test count 12 -> 16 words with sentinels beyond word 16 untouched, count 0 -> no write, fill mode with one source word, and the register effects.

**Warning signs:**
- The CpuFastSet handler calls `gbl_cpu_hle_plan_cpuset`.
- A test with count 12 writes exactly 12 words.
- Bit 26 changes the CpuFastSet behaviour.
- `r3` is `0x170` after CpuFastSet.

**Phase to address:**
P53 (and P50 for the per-service planner).

---

### CP-8: `CpuFastSet` guard and rounding are computed with the wrong span or width

**What goes wrong:**
The guard decides whether the source is in the BIOS/unused region. The existing CpuSet guard uses the *requested* span (`count * unit_width`) and a 32-bit add (`src/cpu.c:2580-2592`). For `CpuFastSet`, the routine reads up to 7 words past the requested source end because of 8-word rounding, and the end can wrap in 32 bits. Common mistakes:
- Guarding the unrounded span, so a source near the boundary reads past it.
- Computing the end in 64 bits, so a 32-bit wrap is missed.
- Checking only the source start (mGBA's HLE does this) or only the end.
- Applying the guard to the destination instead of the source, or treating a guard trip as a normal return with a write.
- Reusing CpuSet's Z-flag effect on the guard path.

**Why it happens:**
The guard is a few lines and looks obviously correct; the rounding and wrap are easy to miss.

**Consequences:**
- A guest read from the BIOS/unused region is not refused, or a legal wrapped range is refused.
- The destination is partially written before the refusal.
- The guard's flag/return effect diverges from the project's documented refusal policy.

**How to avoid:**
- Compute `span = rounded_count * 4` in 32-bit arithmetic; `source_end = source + span` (wrap allowed); refuse when `source < 0x02000000 || source_end < 0x02000000` before any write.
- Keep the refusal a named terminal HLE stop (the project's evidence policy) and document it as project-selected, not hardware.
- Do not copy CpuSet's Z-flag effect to CpuFastSet without evidence; document the abort path.
- Test the boundaries: `0x01FFFFFE`, `0x01FFFFFF`, `0x02000000`, a source whose rounded end wraps, and a fill whose single source word is below the base.
- Ensure no destination write occurs on a refusal; assert the sentinel bytes are unchanged.

**Warning signs:**
- The guard uses `count * 4` rather than `rounded_count * 4`.
- The end is computed in `uint64_t`.
- Only the start is checked.
- The destination changes on a refused call.

**Phase to address:**
P53.

---

### CP-9: `Halt` is a no-op, a terminal stop, or waits on the wrong condition

**What goes wrong:**
`Halt` (SWI `0x02`) writes `0` to `HALTCNT` and returns; it wakes when `(IE & IF) != 0`, ignoring `IME` and `CPSR.I`. Common mistakes:
- Implementing it as a no-op that returns immediately (the guest busy-waits, burning cycles and changing frame timing).
- Implementing it as a terminal stop (the guest never resumes).
- Gating the wake on `IME` or `CPSR.I` (a game that halts with interrupts masked never wakes).
- Clearing `IF` on wake (the handler must see it).
- Entering HALT when an interrupt is already pending (it should return immediately, then the next boundary takes the IRQ).
- Modelling `HALTCNT` writes as a side effect of the SWI but leaving direct `0x04000301` writes unimplemented, so a guest that writes the register instead of calling the SWI busy-waits.

**Why it happens:**
The core already has `GBL_MACHINE_POWER_HALTED` and a wake path, but only the API/tests set it; the guest-triggered path is new. The SWI and the register write are two entry points to the same state.

**Consequences:**
- The game runs too fast or too slow; a `VBlankIntrWait` loop that uses `Halt` may never wake.
- The result reports a terminal stop where the guest expected a wake.
- A direct `HALTCNT` writer silently does nothing.

**How to avoid:**
- Map SWI `0x02` to the existing HALTED state: charge the dispatch, schedule the sequential fetch after the SWI, and set `power_state = HALTED` at execute time. Do not clear `IF`; do not change `IME` or `CPSR.I`.
- If `IF & IE` is already nonzero, return immediately (do not enter HALT); the next boundary takes the IRQ.
- Decide `HALTCNT`: either model the `0x04000301` write (0 = halt, 0x80 = stop) as project-selected, or record it as unmodeled and add a test that detects a direct writer. Do not make it writable as an accidental side effect of the SWI.
- Document the register-effect conflict (GBATEK says unchanged; the GBA BIOS Reference says `r2`/`ip` clobbered) as a project choice; test the chosen effect.
- Test immediate-pending wake, no-`IE` timeout, wake with `IME=0`, wake with `CPSR.I=1`, and a direct `HALTCNT` writer.

**Warning signs:**
- The Halt handler returns without setting the power state.
- `gbl_cpu_wait_halted` is changed to require `IME`.
- `IF` is cleared in the Halt path.
- A `strb r0,[0x04000301]` guest busy-waits to the budget.

**Phase to address:**
P52.

---

### CP-10: The Libretro adapter never installs the HLE mask, and reset clears it

**What goes wrong:**
The adapter's `retro_load_game` resets the machine and loads the ROM but never calls `gbl_machine_set_hle_services` (`adapters/libretro/gamebloke_libretro.c:595-629`). There is no core option (`.info` has `core_options = "false"`, line 18), so a RetroArch session always runs the mask-0 no-BIOS path and stops at the first IRQ. Worse, `retro_reset` calls `gbl_machine_reset`, which clears the mask (`src/machine.c:5779`); even after adding the install, a reset silently disables HLE.

**Why it happens:**
v14.0 wired the mask only through the runner (`runner/run.c:2337-2350`). The adapter predates HLE and has no option plumbing.

**Consequences:**
- The visible session shows the same black/stopped behaviour as v14 and the milestone cannot exit on a visible result.
- A second module build or a hard-coded HLE default is tempting; both break the one-canonical-machine rule or the v7/v8 diagnostic evidence.
- A reset mid-session disables HLE and the game stops at the next IRQ, with no obvious cause.

**How to avoid:**
- Add one runtime core option, `gamebloke_hle` = `none` (default) | `agb-hle`. Advertise it in `retro_set_environment`, set `core_options = "true"` in `.info`, and read it in `retro_load_game` after reset+load. Refuse the load if the setter refuses.
- Re-apply the mask and the HLE boot state after every `gbl_machine_reset` (including `retro_reset`). Add a reset-then-run test that proves HLE is still on.
- Keep `none` as the default so the v7/v8 diagnostic and its evidence are unchanged.
- Do not compile a second module variant; one module, one option, one machine.
- Test: default load -> mask 0; `agb-hle` load -> mask set; reset -> mask re-applied; unknown option value -> refusal.

**Warning signs:**
- The Libretro adapter never calls `gbl_machine_set_hle_services`; only the runner installs the mask.
- `.info` still says `core_options = "false"`.
- A RetroArch session stops at the first IRQ with the default option.
- `retro_reset` has no mask re-apply.

**Phase to address:**
P54 (adapter), P50 (mask/boot-state contract).

---

### CP-11: "Frame delivered" is counted as "valid frame", and input response is assumed

**What goes wrong:**
The visible session is claimed from `frames_delivered`, `video_frame_ok`, or a screenshot. The adapter delivers a video callback on every `retro_run`; after a terminal stop it keeps sending the last frame (or a NULL duplicate if the frontend allows). The existing session report says explicitly that `video_frame_ok` "does not observe per-run capture completeness: when capture is incomplete the adapter delivers stale pixels, which this field cannot tell apart" (`docs/verification.md`, "Libretro session report"). A screenshot of a stale frame is not a fresh valid frame. Similarly, a screenshot after a key press does not prove the guest consumed the input; the frontend may have injected it after the last guest frame.

**Why it happens:**
The callback boundary is the only thing the consumer sees, and a visible image is persuasive. The existing report already documents the gap, but a new "visible session" requirement is easy to write as "a frame appeared."

**Consequences:**
- The milestone claims a valid frame from a duplicate/stale buffer.
- Input response is claimed from a frontend-side key press with no guest-visible change.
- The result cannot be reproduced or falsified.

**How to avoid:**
- Add a per-run capture observation: the frame epoch, `capture_state`, `captured_rows`, and a fresh/duplicate marker. Emit it as a machine-readable log line or a new session-report field; do not infer it from delivery counts.
- Define "valid frame" as a complete 160-row capture with a new epoch after the run, not merely a callback.
- Define "input response" as a guest-visible state change caused by a timed input event: use an owned synthetic ROM whose frame or mailbox changes on a specific button, with a no-input control. For the human RetroArch session, the owner's observation is an observation, not a measurement.
- Keep the deterministic input proof in a headless lane (owned ROM + scripted input) and the human session as a separate `blocking-human` check.
- Test the negative controls: a stopped guest must not report a fresh frame; a no-input session must not show the input response.

**Warning signs:**
- The report has no frame-epoch/capture-completeness field.
- The "valid frame" assertion reads `frames_delivered` or a screenshot only.
- The input proof has no no-input control.
- The session is described as "visible" from a headless consumer.

**Phase to address:**
P54.

---

### CP-12: Rights and evidence laundering (copying code, using the owner BIOS as an oracle, committing Golden Sun artifacts)

**What goes wrong:**
The batch is implemented by porting mGBA's `hle-bios.s` (MPL-2.0), VBA-M's `gbaBios.cpp` (GPL-2.0), or emibios (LGPL-3.0), or by disassembling the owner-supplied `gba_bios.bin` to derive behaviour. The visible session commits a Golden Sun screenshot, a `.srm`, or a trace with commercial content. The jsmolka pass counts or the local Golden Sun progress are presented as CI-verified compatibility. Each crosses a stated boundary.

**Why it happens:**
The reference implementations are right there and look authoritative; the owner BIOS is available locally; a screenshot is the natural artifact for a "visible" milestone.

**Consequences:**
- The authored-HLE claim is no longer clean; the license of the copied source governs the derived code.
- The owner BIOS authorization is file-scoped to local runtime input; using it as a disassembly source exceeds it and taints the "original expression" claim.
- A committed Golden Sun frame or save is copyrighted content in the repository, contrary to the rights policy.
- The evidence ceiling is inflated; local progress becomes a compatibility claim.

**How to avoid:**
- Write original C from GBATEK and the GBA BIOS Reference. Record the per-service `identity_basis` and `identity_sources` in the registry; keep `secondary-source-qualified` where the primary AGB System Call Reference is unlocated.
- Do not read, disassemble, or copy bytes from `private/owner-roms/gba_bios.bin`; it is runtime input only. Do not use mGBA/VBA-M/emibios code as a source.
- Keep Golden Sun local/private: no ROM bytes, frames, saves, or trace with commercial content in the repository or public CI. The tracked evidence is a sanitized record plus an ignored local result.
- Use an owned synthetic HLE ROM for the visible and input proof; the Golden Sun replay records only loader admission, guest progress/stop, frame validity, and save access, with the existing non-claims.
- Write the v15.0 evidence ceiling and enforce it with a gate, as v14.0 did (`docs/v14.0-evidence-ceiling.md`). Keep `agb` v16 and its pins unchanged.
- Treat jsmolka pass counts as "passed before a named profile stop," never as a clean suite pass or compatibility evidence.

**Warning signs:**
- The HLE code structure mirrors another emulator's stub.
- The registry cites a primary source that is not located.
- A `.png`, `.srm`, or trace under version control contains Golden Sun content.
- The milestone summary uses "BIOS support", "compatible", "playable", or "real-time".
- jsmolka results are described as a full pass.

**Phase to address:**
P50 (authority/identity), P53 (implementation review), P54/P55 (evidence ceiling).

---

## Moderate Pitfalls

### MP-1: The registry gate is relaxed instead of extended

**What goes wrong:**
`cmake/CheckHleServices.cmake` pins the schema `gamebloke.hle-services/1`, the service set `{cpuset}`, the SWI `11`, the encodings `DF0B`/`EF0B0000`, and the two cpuset identity sources. Adding services by removing the pins (accept any name/SWI/encoding) keeps the gate green but destroys the closed-registry property. The IRQ trampoline has no SWI, so it does not fit the `/1` schema at all.

**Prevention:**
Bump to `gamebloke.hle-services/2` with a `kind` field (`swi` or `irq`) and per-service `swi`/`encodings`/`identity_sources` pins. Keep the closed set explicit (`cpuset`, `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, `irq`) and add negative controls for unknown, empty, duplicate, misspelled, and wrong-encoding entries. Do not generate the runtime table from JSON at build time; keep the hand-maintained table plus the parity gate.

**Warning signs:**
The gate contains `if(name MATCHES ...)` with no closed set; the IRQ entry has a fake `swi`.

**Phase:** P50.

---

### MP-2: Profile, narrative, and evidence pins drift

**What goes wrong:**
The `agb-hle` profile is pinned in several places: `profiles/agb-hle.json` (`profile_version`, `contract_version`, `bios_provider`), `docs/profile-agb-hle.md` (the pinned `profile_version:` line and the `hle.services` sentence), `contracts/hle-evidence.json`, `tests/gates/test_hle_evidence.py` (`AGB_HLE_VERSION`, `AGB_HLE_CONTRACT_VERSION`, `AGB_HLE_PROVIDER`), the relocation expectation (`bin/gamebloke-run;share/gamebloke/profiles/agb-hle.json`), and the CI/hygiene inventories. Changing the provider list without updating all of them fails several gates, often late.

**Prevention:**
One change updates the JSON, the narrative, the evidence manifest, the gate constants, and the inventories together. Run `profile.lint.agb-hle`, `hle.lint`, `gates.hle.evidence.unit`, and `runner.relocation` before the full suite. Add the new gate ids to `contracts/hle-evidence.json` and the inventory in the same commit; check the neighbor canaries (the v14.0 lesson: inserting an inventory row broke a Phase 44 canary).

**Warning signs:**
`doc-hle-mismatch`, `bad-hle-service`, or `gates.hle.evidence.unit` failures after a profile edit; a manifest `checks` list that omits a new `hle.*` row.

**Phase:** P50.

---

### MP-3: `MASK_ALL` and the runner provider parser disagree with the registry

**What goes wrong:**
`gbl_runner_hle_mask_from_provider` maps only the exact string `hle:cpuset` (`runner/run.c:474-484`). `GBL_HLE_SERVICE_MASK_ALL` is `CPUSET` only (`include/gamebloke/gamebloke.h:620-624`). Adding a registry entry without a mask bit, or a mask bit without updating `MASK_ALL`, yields either a silent no-op or a setter refusal (`HARNESS_FAIL`, `hle-service-mask-refused`). A crafted provider such as `hle:cpuset,unknown` should be refused, not partially enabled.

**Prevention:**
Replace the exact compare with a bounded, exact-name parser over the comma list; map each known name to one bit; refuse the run if any name is unknown, empty, or duplicated. Add a mask-bit uniqueness test, a `MASK_ALL` coverage test (every registry bit is in `MASK_ALL`), and refusal controls for unknown/duplicate/empty names. Keep the 255-byte provider bound.

**Warning signs:**
A new service is registered but never enabled; `set_hle_services` returns `INVALID_ARGUMENT`; a provider with an unknown name still runs.

**Phase:** P50.

---

### MP-4: ARM/Thumb encoding, service extraction, and return PC/ISA

**What goes wrong:**
ARM SWI uses the upper 8 bits of the 24-bit comment: `EF0B0000` is service `0x0B`, while `SWI #0x0B` (`EF00000B`) is service `0x00`. Thumb uses the low 8 bits (`DF0B`). A dispatch that treats them the same is wrong. For a returning service, the PC must advance by 2 (Thumb) or 4 (ARM) and stay in the same ISA; a handler that returns to the wrong state or a misaligned address faults. Conditional ARM SWIs must not dispatch when the condition fails.

**Prevention:**
Keep the existing extraction (`(opcode >> 16) & 0xFF`, `src/cpu.c:3383-3390`) and the Thumb path (`opcode & 0xFF`, `src/cpu.c:2677`). Add a per-service encoding test with both ARM and Thumb forms, including the ARM `SWI #0x0B` trap, a failed condition, and a return-PC/ISA assertion. The registry's `encodings` field is the authority; the gate should check it.

**Warning signs:**
A service works in Thumb but not ARM; an ARM `SWI #0x0B` is dispatched as CpuSet; a returned service continues in the wrong ISA.

**Phase:** P50 (encodings), P52/P53 (return paths).

---

### MP-5: Register and flag effects are generalized across services

**What goes wrong:**
CpuSet's effects (`r3=0x170`, `r2`/flags preserved, `r0/r1` advanced only for 32-bit) are treated as the HLE convention. CpuFastSet preserves `r2` and CPSR but leaves `r3` unspecified; Halt's register effects are a source conflict (GBATEK: unchanged; GBA BIOS Reference: `r2`/`ip` clobbered); IntrWait clobbers `r0-r4`/`ip` (with `r4` restored) and has no return value but clears the flag-word bits. Copying one service's effects to another silently corrupts a caller.

**Prevention:**
Keep a per-service effect table in the registry and in the implementation; assert it in a synthetic ROM that reads the registers after the call. Document project-selected choices where sources conflict. Do not set `r3=0x170` outside CpuSet. Do not set `Z` outside CpuSet unless the chosen service semantics say so.

**Warning signs:**
A shared `gbl_hle_plan` field is used for two services' effects; the CpuFastSet test checks `r3=0x170`; the Halt test asserts "all registers unchanged" without a source label.

**Phase:** P52/P53.

---

### MP-6: BIOS-region guards are inconsistent between services and the destination

**What goes wrong:**
CpuSet guards the source start and end; CpuFastSet guards the source with the rounded span; the destination can be in the BIOS region (writes are ignored on hardware) or in IO/VRAM. A shared guard that checks the destination, or a per-service guard that checks only the start, produces inconsistent refusals. The existing CpuSet guard is a project-selected terminal stop, not a hardware abort; the new service should use the same policy or explicitly document a different one.

**Prevention:**
Centralize the guard policy in one helper with the service's span; document that a guard trip is a project-selected refusal with no write. Test the source start/end boundaries, a destination in the BIOS region, and a destination that crosses a region boundary. Do not turn a hardware "silently does nothing" into a HARNESS/BUS_ERROR stop; choose and document one policy.

**Warning signs:**
Two services compute the guard differently; a refused call partially writes; a destination in BIOS stops the run.

**Phase:** P53.

---

### MP-7: Wait-cycle and result-validator accounting drifts

**What goes wrong:**
The HLE batch adds internal cycles (dispatch/entry), wait cycles (HALT), and handler cycles. The result validator requires `time.cycles` to equal the sum of CPU bus + internal + wait + DMA (`docs/evidence-contract.md:389-397`). A new HLE unit kind that charges an internal cost twice, or a wait that is recorded in `wait_cycles` but also counted as CPU cycles, breaks `bad-time-components` or `time-sum-overflow`. The `phase8` IRQ observation also expects `entered` and `entry_internal_cycles` to match the unit.

**Prevention:**
Charge the HLE dispatch/entry exactly once through `gbl_bus_internal`, record the wait through `gbl_cpu_wait_halted`, and assert the sum in a determinism test. If the trampoline needs a new observation, add an additive `phase8` extension with its own model id and validator reason codes; do not silently widen the existing model. Add a negative control that mutates one counter.

**Warning signs:**
`time.cycles` differs from the component sum; `phase8.irq.entered` is false after a handled IRQ; `entry_internal_cycles` is zero while the unit charged one.

**Phase:** P51/P52 (implementation), P53 (validator).

---

### MP-8: Trace and instruction counts change silently

**What goes wrong:**
The async IRQ entry must not retire a guest instruction. A new HLE unit kind that is not marked asynchronous, or an epilogue treated as an instruction, changes `retired_instructions`, trace records, and the trace `complete` flag. The result validator treats an incomplete trace as non-PASS, and determinism tests compare counts.

**Prevention:**
Mark the trampoline entry and epilogue as machine actions (no retired instruction), emit an exception trace record equivalent to the no-BIOS IRQ path, and keep the trace `complete` flag correct. Add a mask-0 byte-identical comparison (result + trace) and an instruction-count assertion around the IRQ.

**Warning signs:**
The instruction count jumps at each IRQ; the trace loses `GBL_TRACE_EXCEPTION` records; a mask-0 run differs from v14.

**Phase:** P51.

---

### MP-9: Nested or re-entrant IRQs corrupt the trampoline state

**What goes wrong:**
A single `irq_trampoline_active` flag and one sentinel cannot represent two nested IRQs. If the handler re-enables `CPSR.I`/`IME` (or a second source fires before the epilogue), a second trampoline entry overwrites `SPSR_irq`/`LR_irq` and the sentinel state, and the epilogue returns to the wrong place. The real BIOS supports nesting only if the handler saves `SPSR_irq`/`IME` manually; the IRQ stack is only 160 bytes (24 bytes per frame), so nesting is bounded to a few frames.

**Prevention:**
Either refuse a nested entry with a named terminal stop (documented project policy) or implement a small bounded trampoline stack. Test a handler that clears `CPSR.I` and a second source that fires during the handler. Do not rely on a single boolean if nesting is possible.

**Warning signs:**
A handler that re-enables IRQs causes a bus error or a wrong return; the state has one active flag.

**Phase:** P51.

---

### MP-10: A guest-controlled `CpuFastSet` count hangs or overflows the host

**What goes wrong:**
`count` is 21 bits, so a single call can request up to 2,097,151 words (8 MB) and, with rounding, 2,097,152 words. The existing CpuSet planner loops `count` times at execute time and the preflight rejects a unit whose cost exceeds the remaining budget (`src/cpu.c:3569-3572`). If the new service computes the charge in 32-bit arithmetic, skips the preflight, or charges after the loop, a hostile or buggy guest can block the host or wrap the budget.

**Prevention:**
Compute the charge in 64-bit, include the rounded count, preflight it against the remaining budget before any read/write, and keep the loop bounded. Test a huge count -> `TIMEOUT` with no write, and a count whose charge exactly equals the budget.

**Warning signs:**
A CpuFastSet test with a large count runs for a long time; the destination changes on a budget refusal; the charge is computed after the transfer.

**Phase:** P53.

---

### MP-11: The post-fix re-profile compares different guest work or tunes HLE cycles for speed

**What goes wrong:**
The HLE batch replaces BIOS calls, so the guest work after the fix differs from the v13 measurement. Comparing the new FPS to the old number and calling it an improvement is invalid. Tuning the HLE cycle policy (for example 2 cycles/word instead of the measured ~12.9 hardware cycles/word) to raise FPS trades correctness for speed, contrary to the project constraint. Adding a speed threshold or claiming real time violates the characterization-only decision.

**Prevention:**
Bind the re-profile to the exact fixture, build, profile, and guest-work counters (cycles, retired instructions, frame/RAM/audio digests). Compare only like-for-like; if the workload changed, report a new characterization, not a delta. Choose the HLE cycle policy from the documented model before measuring, label it `project-selected`, and do not tune it against a performance target. Keep the re-profile local/private and characterization-only; no threshold, no hosted FPS gate. Reuse the existing phase41/43 harnesses and `sample(1)`; do not add a benchmark library.

**Warning signs:**
A "percent improvement" across different guest work; a cycle policy chosen after seeing FPS; a CI threshold; a new profiler.

**Phase:** P55 (and P53 for the cycle policy).

---

### MP-12: jsmolka pass counts are overclaimed or promoted to CI

**What goes wrong:**
The jsmolka ARM/Thumb/memory ROMs embed Nintendo logo bytes and are local-only; the lane refuses public CI via environment checks (`scripts/run-local-cpu-suites.sh:49-57`). The first-stop numbers are 234 (ARM) and 227 (Thumb), with only 91 and 102 test labels before those stops; memory passes 13/13. Reporting "the suite passes" or adding the lane to CI overclaims and crosses the rights boundary. Running the lane under `agb-hle` changes SWI behaviour; it is not comparable to the default profile.

**Prevention:**
Run the lane under the default `agb` profile, report "passed before a named profile stop" with the exact counts, keep it local-only, and do not add a CI gate. Re-run the source audit if the pinned revision or the derivation changes. Treat pass counts as an external signal, not hardware truth or compatibility.

**Warning signs:**
A CI job invokes the script; a summary says "jsmolka passes"; the lane uses `agb-hle`; the counts are reported without the stop.

**Phase:** P55.

---

### MP-13: The libfuturo shim assumes a format or input contract the library does not have

**What goes wrong:**
libfuturo has `LF_VIDEO_GRAY8`, `LF_VIDEO_RGB24`, and `LF_VIDEO_INDEX8` only; no 15-bit format and no GBA profile. Its input sampling is `LF_INPUT_AT_ADVANCE_START` (one mask per advance). A shim that passes a 480-byte BGR555 stride as RGB24, swaps R/B, ignores bit 15, uses a different 5-to-8 expansion, or assumes intra-frame input timing will produce wrong bytes or a wrong claim. The Phase 21 archive is absent from `main`; the validation cannot run until it is restored from `gsd/v4.0-audio` (commit `a72dd49c`) or the tracked literals are used.

**Prevention:**
Convert BGR555LE to RGB24 with the same `expand5 = (c << 3) | (c >> 2)` as the Libretro adapter, R/G/B byte order, stride 720, extent 115,200. Validate against the Phase 21 literals (row 1 at byte 720 = `ff 00 00 00 ff 00 00 00 00`; BGR555 `0x0010` -> `84 00 00`) and restore the archive first. Document the input-timing gap: one mask per advance is a lossy mapping of Gamebloke's cycle-stamped timeline. Keep the header external, do not vendor it, do not add a GBA profile, and do not file extension requests (owner gate).

**Warning signs:**
The shim reports RGB24 but the stride is 480; a digest matches only at the extremes; the Phase 21 preflight fails; the summary says "libfuturo supports GBA."

**Phase:** P55.

---

### MP-14: The RetroArch session bypasses host policy, creates saves, or commits commercial frames

**What goes wrong:**
The agent attempts to launch the managed macOS RetroArch app, injects keys via Accessibility, or claims a session that was not run. RetroArch creates a `.srm`/savestate despite `libretro_saves=false`/`savestate=false`, or the session commits a Golden Sun screenshot. The milestone's human gate is not preserved.

**Prevention:**
Keep the real RetroArch session owner-run on a permitted host (`blocking-human`); do not retry or bypass the managed launch denial. Prove save denial before mounting the owner file; check no `.srm`/savestate is created. Use the owned diagnostic for screenshots/artifacts; keep Golden Sun frames/saves local and ignored. Record the exact host, build, core option, and observation. Do not claim audio correctness, playability, or real time from the session.

**Warning signs:**
A `srm`/`state` file appears; a screenshot contains Golden Sun; the session is described as automated on macOS; the summary claims playability.

**Phase:** P54.

---

## Minor Pitfalls

| Pitfall | What goes wrong | Prevention | Phase |
| --- | --- | --- | --- |
| IF/IE width | Using `0xFFFF` includes unused bits 14-15; `0x03007FF8` is 16-bit and a 32-bit write clobbers `0x03007FFA` | Mask `0x3FFF`; use 16-bit accesses for `0x03007FF8` | P51/P52 |
| DISPSTAT gating | VBlank IF is gated on DISPSTAT bit 3 (`src/machine.c:562-575`); a game without it never wakes | Do not force IF; test the no-DISPSTAT timeout | P52 |
| IME semantics | IRQ acceptance needs `IME=1` and `CPSR.I=0`; Halt ignores both; IntrWait forces IME and leaves it 1 | Keep the three conditions separate; do not enable IME in the trampoline | P51/P52 |
| `0x03007FFC` mirror | Adding a special case for `0x03FFFFFC`; IWRAM masking already maps it | Use the normal IWRAM path; test the mirror | P51 |
| Provider length | The provider string is bounded at 255 bytes; a long future list can overflow | Keep the bound and a refusal test | P50 |
| Frame pacing | The adapter reports 59.7275 fps; a ~0.1x core runs in slow motion | Record the ratio; do not claim real time; the frontend owns pacing | P54 |
| Audio | The queue drops the oldest frame on overflow; no silence padding | Do not claim audio correctness; keep the queue behavior | P54 |
| Conditional SWI | A failed ARM condition must retire as a no-op, not dispatch | Keep the existing condition check; test a conditional SWI | P52/P53 |
| HALTCNT direct write | The IO register is unmodeled; a direct writer busy-waits | Model it or detect and document it | P52 |
| Halt register conflict | GBATEK and the GBA BIOS Reference disagree on `r2`/`ip` | Choose and label a project effect | P52 |
| CpuFastSet misalignment | Rejecting unaligned addresses; hardware force-aligns | Mask low bits; test | P53 |
| CpuFastSet overlap | Using `memmove`; hardware is a forward LDM/STM block copy | Forward copy; test overlapping ranges | P53 |
| CpuFastSet fill `r0` | Advancing `r0` in fill mode without a source basis | Document the chosen effect; test | P53 |
| Reset re-apply | A reset clears the mask (`src/machine.c:5779`) | Re-apply the mask and boot state after every reset | P50/P54 |
| Core option default | Defaulting to `agb-hle` changes the v7/v8 diagnostic evidence | Default `none`; test | P54 |
| Phase 21 archive | The archive is absent from `main`; the libfuturo validation cannot run | Restore it or use the tracked literals | P55 |
| CI timeout | Copying a timeout instead of measuring | Use ~1.5x observed maximum; recalibrate on runner image change | P53/P55 |
| Inventory canaries | Inserting a row breaks a neighbor canary (v14.0 lesson) | Update neighbors and hygiene in the same change | P50 |
| Absolute paths | Plan artifacts embed an absolute home-directory path | Use repo-relative or `~` forms | P50/P55 |
| Gate-only plans | A new gate without a behavior test (process brake) | Require a behavior test with each new gate | P50/P55 |

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
| --- | --- | --- | --- |
| One shared `gbl_hle_plan` for all services | Less code now | Service semantics entangle; the next service needs a refactor | Never; add the operation tag now |
| Trampoline acks IF / writes `0x03007FF8` | Synthetic tests pass without a real handler | Wrong guest behavior; evidence inverted | Never |
| `IntrWait` waits on IF and suppresses the handler | Simple, deterministic | Skips per-frame IRQ work; diverges from hardware | Only as a documented, named fallback if the handler-running design is proven infeasible |
| Skip the IRQ stack frame | Avoids the `SP_irq=0` problem | Clobbers interrupted `r0-r3/r12` | Never; initialize the stack and keep the frame |
| Hard-code HLE on in the adapter | Visible session works immediately | Breaks the v7/v8 diagnostic evidence and one-machine rule | Never; use the core option with default `none` |
| Compile a second module for HLE | No option plumbing | Two cores, drift, packaging cost | Never |
| Tune HLE cycles for FPS | Better numbers | Trades correctness for speed | Never |
| Use the owner BIOS as an oracle | Faster semantics | Exceeds the authorization; taints authored HLE | Never |
| Promote jsmolka to CI | More coverage | Rights violation and a false compatibility signal | Never |
| New benchmark/profiler library | Familiar tooling | Dependency and codegen cost; no speed gate | Not for this milestone |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
| --- | --- | --- |
| Runner provider -> mask | Exact `strcmp("hle:cpuset")`; partial enable on unknown names | Bounded exact-name parser; refuse unknown/duplicate/empty |
| Profile -> machine boot state | Applying `SP_irq` on a running machine or not at all | Apply once after reset+load; re-apply after every reset |
| Profile -> narrative | Updating JSON only | Update JSON, narrative, evidence manifest, gate constants, inventories together |
| Registry -> runtime table | Adding a JSON row without a handler | Per-service planner + parity/behaviour tests |
| Libretro -> HLE | No option; mask lost on reset | Core option default `none`; install after load; re-apply on reset |
| Libretro -> frame evidence | Counting callbacks as valid frames | Per-run epoch/capture observation; fresh-frame assertion |
| Runner -> result | New unit kind changes the time sum or trace | Additive observation with a model bump; determinism sum test |
| jsmolka lane | Adding it to CI or calling it a full pass | Local-only; report "passed before a named stop" |
| libfuturo | Passing BGR555 as RGB24 or assuming intra-frame input | RGB24 stride 720, R/G/B, `expand5`; document the input gap |
| RetroArch | Agent launch, saves, commercial screenshots | Owner-run host; save denial; owned diagnostic artifacts |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
| --- | --- | --- | --- |
| HLE transfer loop dominates | FPS drops after enabling CpuFastSet | Measure with guest-work counters; keep the loop bounded | Large tile/palette copies |
| HLE cycle policy too cheap | Emulator faster than hardware; timing-dependent guest diverges | Choose and label the model before measuring | Games that time CpuFastSet |
| IRQ trampoline per-frame overhead | FPS drops with VBlank IRQs | Measure entry cost; keep it one charge | Every frame |
| Comparing different workloads | A false "improvement" | Bind guest work; characterize, do not compare | Any HLE batch |
| Re-profiling with a debug/sanitizer build | Misleading numbers | Release, unsampled, same harness | Any re-profile |
| CI timeout copied from another gate | Flaky red or a long hang | ~1.5x observed maximum; recalibrate | Runner image change |

## Rights and Evidence Mistakes

| Mistake | Risk | Prevention |
| --- | --- | --- |
| Porting mGBA/VBA-M/emibios code | License obligations; not original expression | Original C from GBATEK/GBA BIOS Reference; review |
| Disassembling the owner BIOS | Exceeds the file-scoped authorization; taints HLE | Runtime input only; no bytes/disassembly |
| Committing Golden Sun frames/saves/traces | Copyrighted content in the repo | Owned synthetic artifacts; local/private Golden Sun |
| Presenting local progress as CI-verified | Inflated compatibility claim | Separate local/public lanes; evidence ceiling |
| Calling the batch "BIOS support" | False equivalence | Name the HLE services; explicit non-claims |
| Treating jsmolka as an oracle | False accuracy signal | "Passed before a named stop"; no compatibility claim |
| Filing libfuturo extension requests | External publication without approval | Draft only; owner gate |
| Adding a speed threshold | Violates characterization-only | No gate; record the ratio and host |

## "Looks Done But Isn't" Checklist

- [ ] **Registry:** every service has a distinct planner, a mask bit in `MASK_ALL`, a per-service pin, and a behaviour test. Verify the parity gate fails on a missing handler.
- [ ] **Trampoline:** the handler sees `IF` intact; the handler's ack and `0x03007FF8` update are the only writes; `r0-r3/r12` are restored. Verify with a handler that reads `IF` and a control that omits the flag word.
- [ ] **Boot state:** `SP_irq` is `0x03007FA0` at the first handler entry; a reset restores it. Verify inside the handler.
- [ ] **Return:** `BX LR`, `POP {pc}`, `LDMFD`, and `SUBS PC, LR, #4` all resume at the interrupted instruction. Verify all four.
- [ ] **IntrWait:** the handler runs during the wait; the wait returns only after the flag word matches; `IME` is 1; `IE` and `CPSR.I` are unchanged. Verify the handler's counter and the flag word.
- [ ] **Halt:** a pending interrupt returns immediately; `IME`/`CPSR.I` do not gate the wake; `IF` is not cleared. Verify all three.
- [ ] **CpuFastSet:** count 12 writes 16 words; count 0 writes nothing; bit 26 is ignored; `r2`/CPSR are preserved; the guard uses the rounded wrapped span. Verify with sentinels.
- [ ] **Adapter:** default `none` leaves mask 0; `agb-hle` installs the mask; reset re-applies it. Verify all three.
- [ ] **Visible frame:** the report names a new epoch and a complete 160-row capture, not just a callback. Verify a stopped guest does not report fresh.
- [ ] **Input:** a timed button produces a guest-visible change with a no-input control. Verify both sessions.
- [ ] **Rights:** no BIOS bytes, no commercial artifact, no copied emulator code, no save file. Verify the gates and the manifest.
- [ ] **Evidence:** the v15.0 ceiling is written and enforced; `agb` v16 and its pins are unchanged. Verify `gates.hle.evidence.unit` and the profile lint.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
| --- | --- | --- |
| CpuSet planner leak | MEDIUM | Add the operation tag, split the planner/executor, add per-service tests, re-run the suite |
| Trampoline acks IF | MEDIUM | Remove the ack/flag writes, move them to the synthetic handler, add the two controls, re-run |
| IntrWait on IF / handler suppressed | HIGH | Replace the wait state with the flag-word state machine; re-test with a real handler; re-attribute Golden Sun |
| Missing boot state | LOW | Add the profile section and the apply-once call; test `SP_irq`; re-run |
| Sentinel/return bug | MEDIUM | Push the original LR, use a readable sentinel, recognize `sentinel - 4`, test all return forms |
| Handler pointer crash | LOW | Validate region/alignment; named stop; test zero/BIOS/unaligned |
| CpuFastSet decode reuse | MEDIUM | Separate plan/executor; rounded count; register effects; re-test |
| Guard wrong span | LOW | Use the rounded 32-bit wrapped span; boundary tests |
| Halt no-op/stop | LOW | Map to HALTED; immediate-pending return; wake tests |
| Adapter mask missing | LOW | Add the option, install after load, re-apply on reset; test |
| Stale frame claim | MEDIUM | Add the per-run capture observation; re-run the session; correct the claim |
| Rights/overclaim | HIGH | Remove the artifact/code, rewrite the ceiling, re-run the gates, record the correction |
| jsmolka overclaim | LOW | Reword to "passed before a named stop"; keep local |
| libfuturo format bug | LOW | Reuse the `expand5`/stride; restore Phase 21; compare literals |
| Re-profile mismatch | MEDIUM | Re-bind guest work; report a new characterization; remove the delta |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
| --- | --- | --- |
| CP-1 planner leak | P50, P52/P53 | Per-service synthetic ROMs; parity gate; missing-handler control |
| CP-2 trampoline ack | P51 | Handler reads IF; two flag-word/ack controls; trace |
| CP-3 IntrWait wait condition | P52 | Handler counter advances; flag-word match; `IE`/`CPSR.I` unchanged |
| CP-4 boot state | P50/P51 | `SP_irq` observed in the handler; reset re-apply |
| CP-5 sentinel return | P51 | Four return forms resume at the interrupted instruction |
| CP-6 handler pointer | P51 | Zero/BIOS/unaligned/ROM/IWRAM/Thumb-bit controls |
| CP-7 CpuFastSet decode | P53 | Count 12 -> 16 words; bit 26 ignored; register effects |
| CP-8 CpuFastSet guard | P53 | Boundary/wrap/rounded-span tests; no write on refusal |
| CP-9 Halt | P52 | Immediate-pending, no-IE timeout, IME/I-mask wake, direct HALTCNT |
| CP-10 adapter mask | P54 | Default none; agb-hle; reset re-apply |
| CP-11 valid frame/input | P54 | Fresh epoch; no-input control; stopped-guest negative |
| CP-12 rights/overclaim | P50/P53/P54/P55 | Evidence ceiling gate; manifest rights; no commercial artifact |
| MP-1 registry relaxation | P50 | Closed-set negative controls; per-service pins |
| MP-2 profile drift | P50 | `profile.lint.agb-hle`, `hle.lint`, evidence gate, relocation |
| MP-3 mask/parser | P50 | Mask-bit uniqueness; `MASK_ALL`; unknown-name refusal |
| MP-4 encoding/return | P50/P52/P53 | ARM+Thumb forms; ARM `SWI #0x0B` trap; ISA/PC assertion |
| MP-5 register effects | P52/P53 | Per-service register assertions |
| MP-6 guard policy | P53 | Source/destination boundary tests; one refusal policy |
| MP-7 time accounting | P51/P52/P53 | `time.cycles` sum; `phase8` observation; mutation control |
| MP-8 trace/instruction counts | P51 | Mask-0 byte-identical; trace exception record; count assertion |
| MP-9 nested IRQs | P51 | Re-enable-I handler; named stop or bounded stack |
| MP-10 count DoS | P53 | Huge-count TIMEOUT; no write; exact-budget test |
| MP-11 re-profile | P55 | Guest-work counters; characterization-only; no threshold |
| MP-12 jsmolka | P55 | Local-only; "passed before a named stop"; audit |
| MP-13 libfuturo | P55 | RGB24 stride 720; Phase 21 literals; input-gap note |
| MP-14 RetroArch host | P54 | Owner-run; save denial; owned artifacts |

## Sources

Repository, read directly this session:

- `.planning/PROJECT.md`, `.planning/RETROSPECTIVE.md`, `AGENTS.md`, `docs/evidence-contract.md`, `docs/verification.md`, `docs/v14.0-evidence-ceiling.md`, `docs/profile-agb-hle.md`, `docs/jsmolka-source-audit.md`.
- `src/cpu.c` (HLE dispatch `2525-2654`, CpuSet plan `2542-2622`, execute `5004-5085`, IRQ sampling `5372-5410`, exception prepare `668-676`, enter/stop `797-820`, HALT wait `4885-4930`, preflight `3495-3620`, ARM SWI `3383-3390`).
- `src/machine.c` (PPU IF gating `562-575`, reset/mask `5779`, setter `5957-5967`, reset banks `5843-5860`).
- `src/hle_services.h`, `include/gamebloke/gamebloke.h` (mask bits, stop reasons).
- `runner/run.c` (provider parser `474-484`, mask install `2337-2350`), `runner/result.c` (`1854-1859`).
- `adapters/libretro/gamebloke_libretro.c` (`retro_run` `424-563`, `retro_reset` `411-422`, `retro_load_game` `595-629`), `gamebloke_libretro.info` (`core_options = "false"`).
- `contracts/hle-services.json`, `contracts/hle-evidence.json`, `profiles/agb.json`, `profiles/agb-hle.json`, `cmake/CheckHleServices.cmake`, `cmake/CheckProfile.cmake`, `tests/gates/test_hle_evidence.py`, `tests/gates/hle_runner.cmake`, `scripts/run-local-cpu-suites.sh`.
- `.planning/research/v14.0-MILESTONE-SCOPE.md`, `.planning/research/GBA-BIOS-REPLACEMENTS.md`, and the parallel `v15.0-first-visible-session/FEATURES.md`, `ARCHITECTURE.md`, `STACK.md`.

External references, read this session:

- GBATEK, GBA Interrupt Control: <https://problemkaputt.de/gbatek-gba-interrupt-control.htm>.
- GBATEK, BIOS Halt Functions: <https://problemkaputt.de/gbatek-bios-halt-functions.htm>.
- GBATEK, BIOS RAM Usage: <https://problemkaputt.de/gbatek-bios-ram-usage.htm>.
- GBATEK, BIOS Memory Copy (CpuSet/CpuFastSet): <https://problemkaputt.de/gbatek-bios-memory-copy.htm>.
- GBA BIOS Reference, IntrWait: <https://retrointernals.github.io/gba-bios-reference/swi_04_intrwait/>.
- GBA BIOS Reference, CpuFastSet: <https://retrointernals.github.io/gba-bios-reference/swi_0C_CpuFastSet/>.
- GBA BIOS Reference, IRQ boot/IWRAM: <https://retrointernals.github.io/gba-bios-reference/10_irq_boot_and_iwram/>.
- mGBA HLE BIOS stub (read as a reference implementation, not copied): <https://github.com/mgba-emu/mgba/blob/master/src/gba/hle-bios.s>.

Labels: GBATEK and the GBA BIOS Reference are secondary/community sources, not Nintendo-issued and not hardware qualification. The AGB System Call Reference remains unlocated; service identity stays `secondary-source-qualified`. Nothing in this file establishes Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, presentation, or hardware qualification.

---
*Pitfalls research for: v15.0 First Visible Session — HLE batch and visible session*
*Researched: 2026-12-09*
