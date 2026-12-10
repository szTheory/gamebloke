# Feature Research — v15.0 HLE Batch

**Domain:** GBA BIOS High-Level Emulation (HLE) for a bounded milestone
**Researched:** 2026-12-09
**Confidence:** MEDIUM (semantics are well documented by two independent
secondary sources; service identity and register/timing effects are not
primary-source-qualified)

Labels used throughout: **[F]** source-verified fact (from the cited source),
**[I]** inference, **[R]** recommendation, **[U]** unknown, **[O]** owner
decision.

## Scope and method

This file covers only the **new HLE batch** for v15.0 First Visible Session:
the BIOS IRQ trampoline/dispatcher, SWI `0x05` `VBlankIntrWait`, SWI `0x04`
`IntrWait`, SWI `0x02` `Halt`, and SWI `0x0C` `CpuFastSet`. It does not cover
the visible RetroArch session, the post-fix re-profile, the jsmolka lane, or
the libfuturo prototype.

The v14.0 replay stopped `no-bios-irq` at PC `0x08006866` after `198,573`
cycles under `agb-hle` (`hle:cpuset`). That stop is the IRQ entry path, not a
SWI. The IRQ trampoline is therefore the gate for everything else in this
batch: `VBlankIntrWait`/`IntrWait` cannot work unless the guest IRQ handler
runs and writes the BIOS flag word.

Two source families are used and kept distinct:

- **Primary/authoritative:** ARM7TDMI TRM (exception entry/return), Nintendo
  AGB Programming Manual (SWI convention, IWRAM map; consulted through a
  third-party-hosted copy).
- **Secondary/community:** GBATEK (problemkaputt.de) and the GBA BIOS
  Reference (retrointernals.github.io). Both are reverse-engineered
  documentation. GBATEK is the project's existing `REF` source for many
  profile values; the GBA BIOS Reference explicitly labels some pages
  "hardware-verified" and others "draft (static analysis only)". Agreement
  between them is useful cross-checking, not hardware truth.

**No Nintendo BIOS bytes, BIOS disassembly, or other emulator's HLE source may
be used.** The mGBA (MPL-2.0), VBA-M (GPL-2.0), and emibios (LGPL-3.0)
implementations are comparison material only.

## Feature Landscape

### Table Stakes (required for the bounded milestone)

These are the minimum capabilities without which the route cannot pass
`no-bios-irq` and the milestone cannot claim the named batch. "Table stakes"
here means table stakes **for this milestone**, not for a general-purpose GBA
emulator (where every SWI would qualify).

| Feature | Why Expected | Complexity | Notes |
|---|---|---|---|
| Closed-registry extension for `intrwait`, `vblankintrwait`, `halt`, `cpufastset` plus the IRQ trampoline | The `agb-hle` provider is a closed registry; unknown names must still refuse. The new services must be deliberate contract entries, not implicit behavior. | MEDIUM | Requires a schema decision because the IRQ trampoline has no SWI number/encoding (see Integration). |
| Correct ARM and Thumb SWI dispatch | Thumb `DFnn` and ARM `EFnn0000` must map to the same service; ARM interprets only the upper 8 bits of the 24-bit comment. | LOW | Existing decoder already extracts `(opcode >> 16) & 0xFF` for ARM and the low byte for Thumb. A naive ARM `SWI #0x05` (`EF000005`) is service 0, not 5. |
| IRQ trampoline: save/restore and handler call | The BIOS dispatcher at `0x128` saves `{r0-r3,r12,r14}` on the IRQ stack, loads the user handler pointer from `0x03007FFC`, calls it in ARM state, then restores and returns with `subs pc,lr,#4`. Without it the core stops at IRQ entry. | **HIGH** | This is an exception-path dispatcher, not a single HLE unit. It needs a return trap after the guest handler (see Service Semantics). |
| IRQ handler-pointer guard | If `0x03007FFC` is zero or not a readable/executable address, stop with a named refusal instead of jumping to garbage. | LOW | On hardware a zero pointer jumps to BIOS `0x0`; under HLE that would be a BIOS fetch. A named stop preserves evidence. |
| `IntrWait` (`0x04`) semantics | `r0` = discard/ack flag, `r1` = IE/IF-format mask; force `IME=1`; wait on the BIOS flag word at `0x03007FF8`; clear matched bits on return. | **HIGH** | The wait must allow the guest IRQ handler to run. It is a machine wait state, not an atomic register edit. |
| `VBlankIntrWait` (`0x05`) semantics | Thin wrapper: set `r0=1`, `r1=1`, fall through to `IntrWait`. | LOW | Reuse `IntrWait`; do not duplicate the wait logic. |
| `Halt` (`0x02`) semantics | Enter the machine HALT state; wake on `(IE & IF) != 0` independent of `IME` and `CPSR.I`; return to the next instruction; immediate return if already pending. | MEDIUM | The core already has a HALT power state and `IE&IF` wake path; map the SWI onto it. |
| `CpuFastSet` (`0x0C`) semantics | 32-bit block copy/fill: `r0` source, `r1` destination, `r2` bits 0-20 word count, bit 24 fill; GBA rounds count up to a multiple of 8 words; source guard below `0x02000000`. | MEDIUM | Must **not** reuse `CpuSet`'s control decode (bit 26 is not a datasize bit here; count rounds up and can overshoot). |
| Semantic tests and negative controls | Every new service needs a positive memory/register/flag effect and a control that an unsupported SWI or invalid IRQ pointer still stops. | MEDIUM | Owned synthetic ROMs in public CI; Golden Sun stays local-only. |
| Evidence labels and result contract | Service identity is secondary-source-qualified; timing and unmeasured register effects are project-selected; no Nintendo BIOS equivalence. | LOW | Extend the existing `hle-services.json` / profile / result narrative. |

### Differentiators (valuable fidelity, not required for the bounded milestone)

| Feature | Value Proposition | Complexity | Notes |
|---|---|---|---|
| Exact BIOS flag-word helper behavior | Models the `0x358` helper's IME-mask window, read-modify-write, XOR-clear, and Z result. Improves compatibility for games that inspect flags. | MEDIUM | Useful after the route passes; not needed to prove the wait works. |
| `r0=0` immediate-return path and the first-iteration ROM-store quirk | Reproduces the measured ~95-cycle immediate return and the "no real halt on the first iteration" bug. | MEDIUM | Only observable in timing-sensitive tests; the semantic result (return when flag already set) is table stakes. |
| BIOS-default stack initialization (`SP_irq`, `SP_svc`, `SP_usr`) | Under direct-start the register banks are zero; if the game relies on BIOS-set `SP_irq=0x03007FA0`, the trampoline push has nowhere valid to go. | MEDIUM | Could be a profile-level `hle.bios_stack_init` policy; must be labeled project-selected BIOS-boot emulation. |
| Exact dispatcher stack-frame layout | Reproduces the `stmfd` frame so a handler that inspects `SP_irq` sees hardware-like memory. | LOW | Most handlers do not inspect the frame. |
| `CpuFastSet` overshoot and measured register effects | Reproduces writing up to 7 words past the requested destination, reads past the source, and the observed `r0/r1` advancement / `r3` garbage. | MEDIUM | Hardware-faithful but memory-clobbering; document the bounds policy. |
| Hardware-measured cycle counts | Adds calibration data for the waits and block copies. | MEDIUM | Secondary-source measurements; cannot be reproduced by the one-cycle bus model without calibration. |
| `HALTCNT` as a guest-writable register | Lets guest code halt directly (`0x04000301`), not only through SWI `0x02`. | MEDIUM | Broader than the milestone; keep separate. |
| SVC/System-mode modeling for SWI calls | Reproduces the BIOS SWI dispatcher's `SPSR,R11,R12,R14` push and System-mode entry. | MEDIUM | Invisible to most games; HLE bypass is acceptable and must be documented. |
| Nested IRQ support | Allows handlers to re-enable IRQs and nest. | HIGH | Out of scope; the BIOS dispatcher does not save `r4-r11`, so nesting is a guest responsibility. |

### Anti-Features (do not build in this milestone)

| Anti-Feature | Why Requested | Why Problematic | Alternative |
|---|---|---|---|
| Executing or bundling Nintendo BIOS bytes | "Just run the real BIOS" would pass everything. | Rights boundary; the owner BIOS is local-only and the G4 gate remains open. No BIOS bytes in source, CI, or artifacts. | Authored HLE from specifications, with labeled evidence. |
| Copying mGBA/VBA-M/emibios HLE code | Faster to implement. | License contamination and non-original expression; violates the project's rights rule. | Original C17 implementation from GBATEK/GBA BIOS Reference semantics. |
| Implementing the whole SWI table | "Coverage" looks better. | Unbounded scope; each service has its own guards and edge cases. The milestone is a named batch, not all-SWI. | Only `0x02`, `0x04`, `0x05`, `0x0C` plus the IRQ trampoline. Record the next stop and stop. |
| Nested IRQ, FIQ, Stop/Sleep, CustomHalt | "Completeness". | The GBA uses only IRQ as a hardware source; nesting is guest-managed; Stop/Sleep need power modeling. | Keep the IRQ trampoline non-nesting and single-source. |
| Hardware-exact cycle counts as a gate | "Accuracy". | The one-cycle bus model cannot reproduce measured block-copy cycles without calibration; a gate would be false precision. | Characterize; label project-selected. |
| Synthesizing writes to `0x03007FF8` on the guest's behalf | Makes `IntrWait` "just work". | The documented contract is that the **user handler** writes the flag word; synthesizing hides a real handler bug and diverges from hardware. | Run the guest handler; let it write the flag. Refuse/timeout honestly if it never does. |
| Auto-installing a default IRQ handler | Avoids a zero pointer. | Hardware does not install one; games install their own. A default handler changes guest-visible state and can mask a missing setup. | Guard the zero/invalid pointer with a named stop. |
| Treating the IRQ trampoline as a plain SWI registry entry | Reuses the existing schema. | The trampoline has no SWI number or `DFnn`/`EFnn0000` encoding; forcing it into `swi: <number>` corrupts the registry meaning. | Add an explicit `kind` (SWI vs exception) or a separate `hle.irq` capability, with a deliberate schema bump. |
| Using the owner BIOS as a behavioral oracle | Resolves unknowns. | The file-scoped permission is runtime input only; it does not authorize disassembly or deriving HLE behavior from it. | Use specifications; label secondary-source identity. |
| Claiming compatibility/playability from local progress | The replay advances. | Local Golden Sun progress is one build/host; presentation and playability remain `blocking-human`. | Report stop reason, frame validity, save access, and presentation separately. |
| Making `HALTCNT` writable as a side effect of SWI `0x02` | Convenient. | Expands guest-visible I/O behavior and the profile surface without evidence. | Implement `Halt` as a machine power-state transition; defer `HALTCNT` to its own scope. |
| Exact-count `CpuFastSet` (no round-up/overshoot) | Simpler and "safer". | Diverges from the documented GBA behavior (round up to 8 words); a game relying on the block behavior would differ. | Reproduce round-up/overshoot and document the bounds/guard policy. |

## Service Semantics Reference

This section is the source-cited detail the requirements writer and planner
need. Each subsection separates documented facts from project choices.

### 1. BIOS IRQ trampoline / dispatcher

**Encoding / entry.** Not a SWI. The IRQ vector at `0x00000018` branches to
`0x00000128`. The CPU enters IRQ mode, `SPSR_irq = CPSR`, `LR_irq = address of
the next instruction + 4`, `CPSR.I = 1`, and `CPSR.T = 0` (ARM state)
**[F]** — ARM7TDMI exception entry; GBATEK's handler listing and the GBA BIOS
Reference both describe the ARM-state dispatcher.

**Dispatcher sequence** **[F]** (GBATEK, GBA BIOS Reference):

```text
00000128  stmfd  r13!,{r0-r3,r12,r14}   ; save to SP_irq
0000012C  mov    r0,04000000h           ; I/O base
00000130  add    r14,r15,0h             ; return address = 00000138h
00000134  ldr    r15,[r0,-4h]           ; jump to [03FFFFFCh] = [03007FFCh]
00000138  ldmfd  r13!,{r0-r3,r12,r14}   ; restore from SP_irq
0000013C  subs   r15,r14,4h             ; return; CPSR = SPSR_irq
```

- The user handler pointer is a **32-bit ARM code address** stored at
  `0x03007FFC` (mirror `0x03FFFFFC`) **[F]** (GBATEK). The dispatcher enters
  the handler in ARM state; a Thumb handler needs its own veneer. On ARM7TDMI,
  `LDR PC` does not switch to Thumb, so a pointer with bit 0 set is aligned
  down and still executed as ARM **[I]** (ARM7TDMI ARMv4T behavior; the
  sources say "ARM code").
- The dispatcher saves **only** `r0-r3, r12, r14`. It does **not** save
  `r4-r11`; a handler that uses them must preserve them itself **[F]**.
- The dispatcher does **not** read or acknowledge `REG_IF` and does **not**
  update `0x03007FF8`; that is entirely the user handler's job **[F]** (GBA
  BIOS Reference, GBATEK).
- Return is `subs pc, lr, #4` after restoring the original `LR_irq`, which
  lands on the interrupted next instruction and restores `CPSR` from
  `SPSR_irq` **[F]**.
- The user handler acknowledges the cause by writing `1` to the matching
  `REG_IF` bit (`0x04000202`) and returns with `BX LR` (`R14_irq`)
  **[F]** (GBATEK). The handler may switch to Thumb manually; nested handlers
  must save `SPSR_irq` and `r4-r11` **[F]**.

**Stacks and BIOS state** **[F]** (GBATEK IWRAM map):

| Address | Size | Use |
|---|---|---|
| `0x03007F00` | 160 B | default `SP_irq` area (grows down from `0x03007FA0`) |
| `0x03007FA0` | 64 B | default `SP_svc` area (top `0x03007FE0`) |
| `0x03007FE0` | — | default `SP_svc` top |
| `0x03007FF0` | 4 B | sound buffer pointer |
| `0x03007FF8` | 2 B | BIOS interrupt check flag for `IntrWait`/`VBlankIntrWait` |
| `0x03007FFC` | 4 B | user IRQ handler pointer (ARM code) |

All are mirrored at `0x03FFFFxx`.

**Gamebloke implications:**

- **[I]** The existing core stops `GBL_CPU_STOP_IRQ_NO_BIOS` after exception
  entry and before vector fetch (`src/cpu.c`). The HLE path must replace that
  stop only when the IRQ capability is enabled; the no-BIOS control must
  remain the negative test.
- **[I]** The trampoline is not a single-unit HLE SWI. After the handler is
  entered, guest code runs for many instructions, and its return must be
  intercepted. A practical design sets `LR` to the dispatcher's `0x138`
  return address (or a documented HLE sentinel) and adds a return trap that
  restores `{r0-r3,r12,r14}` and `CPSR` from `SPSR_irq`. This is the highest
  complexity item in the batch.
- **[U]/[R]** Under direct-start the register banks are zero, so `SP_irq = 0`
  unless the game sets it. A `stmfd` to `0xFFFFFFE8..0xFFFFFFFC` is unmapped;
  the handler would run with an invalid IRQ stack and the restore would read
  open bus. The game may set `SP_irq` itself, or may rely on BIOS boot. This
  is unverified for Golden Sun. Options: (a) a profile-level
  `hle.bios_stack_init` that sets `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`
  (source: GBATEK IWRAM map, labeled project-selected BIOS-boot emulation);
  (b) use a dedicated HLE IRQ stack internally; (c) guard and stop. Test
  before choosing.
- **[R]** Guard `0x03007FFC == 0` or a non-readable pointer with a named
  refusal; do not jump to BIOS `0x0`.

### 2. SWI `0x05` `VBlankIntrWait` and SWI `0x04` `IntrWait`

**Encoding.** Thumb `DF05` / ARM `EF050000` for `VBlankIntrWait`; Thumb `DF04`
/ ARM `EF040000` for `IntrWait` **[F]** (GBATEK BIOS Functions: ARM interprets
only the upper 8 bits of the 24-bit comment; Thumb uses the 8-bit immediate).

**`VBlankIntrWait` (entry `0x328`)** **[F]** (GBATEK, GBA BIOS Reference):

- Sets `r0 = 1` (discard pending) and `r1 = 1` (VBlank mask bit 0), then
  falls through to `IntrWait` at `0x330`.
- Requires `DISPSTAT` (`0x04000004`) bit 3, `IE` bit 0, `IME` enabled, and a
  handler that ORs bit 0 into `0x03007FF8`. Without them it hangs.
- Returns after the next VBlank is serviced and acknowledged; phase-dependent
  and within one frame. Measured returns: `32,552`, `123,218`, `227,255`
  cycles (1.94/7.34/13.55 ms) **[F]** (GBA BIOS Reference, hardware-verified).
- Forced blank (`DISPCNT.7`) does not suppress VBlank IRQs **[F]**.

**`IntrWait` (entry `0x330`)** **[F]** (GBATEK, GBA BIOS Reference):

| Register | Meaning |
|---|---|
| `r0` | `0` = return immediately if the old flag is already set; nonzero = discard pending requested bits, then wait for a new one |
| `r1` | interrupt flag(s) to await, in `IE`/`IF` format; bit 0 = VBlank; only the low 16 bits are meaningful |
| `r2` | DSi7 only; not applicable to GBA |

- Forcefully sets `IME = 1` **[F]** (GBATEK).
- Uses the 16-bit BIOS flag word at `0x03007FF8` (mirror `0x03FFFFF8`),
  maintained by the **user IRQ handler**, not the dispatcher **[F]**.
- Helper at `0x358`: disable `IME`, read the flag word via `[0x04000000-8]`,
  compute `mask & flags`; if nonzero, XOR-clear the matched bits and write
  back; re-enable `IME`; return with `Z` set when no match **[F]**.
- Main loop: if `r0 != 0`, call the helper once to discard; write `0` to
  `HALTCNT` (`0x04000301`) to halt; after wake, call the helper; if no match,
  halt again; else return **[F]**.
- No explicit return value; `r0-r4` and `ip` are clobbered, `r4` restored
  **[F]** (GBA BIOS Reference). GBATEK states no return value and that the
  selected flags are cleared in the BIOS RAM word on return **[F]**.
- `r0 = 0` first-iteration quirk: the initial helper call is skipped, `ip` is
  not yet the I/O base, and the first `HALTCNT` store lands in ROM (no real
  halt). With the bit already pending it returned in ~95 cycles; with the bit
  clear it slept normally **[F]** (GBA BIOS Reference, flagged for
  confirmation).
- Without a handler that mirrors serviced bits into `0x03007FF8`,
  `IntrWait` can wait indefinitely **[F]**.

**Gamebloke implications:**

- **[I]** The wait condition is the **flag word**, not `IF & IE`. A handler
  that acknowledges `IF` but forgets `0x03007FF8` will make the HLE hang
  exactly as hardware does. Do not "fix" this by reading `IF`.
- **[I]** `IntrWait` must be a machine wait state that lets the IRQ
  trampoline and guest handler run. It cannot be a single atomic unit.
- **[I]** The existing HALT wait path (`gbl_cpu_wait_halted`, wake on
  `IF & IE`) is a good base, but `IntrWait` wakes, checks the flag word, and
  re-halts if unmatched. Reuse the wait/deadlock/timeout policy and add the
  flag-word check.
- **[R]** Model `VBlankIntrWait` as `IntrWait(1, 1)`; do not fork the logic.
- **[R]** For the bounded milestone, the table-stakes observable is: force
  `IME=1`; if `r0 != 0`, clear `(flag_word & r1)`; wait until
  `(flag_word & r1) != 0`; clear those bits; return. The first-iteration ROM
  store is a differentiator, not a gate.
- **[U]** Whether Golden Sun's handler writes `0x03007FF8` is unverified.
  If it does not, `VBlankIntrWait` will hang and the milestone must record
  that as the next stop rather than synthesize the write.

### 3. SWI `0x02` `Halt`

**Encoding.** Thumb `DF02` / ARM `EF020000` **[F]**.

**Semantics** **[F]** (GBATEK BIOS Halt Functions; GBA BIOS Reference,
hardware-verified):

- Entry `0x1A0`; sets `r2 = 0` and falls into the shared tail at `0x1AC`
  (shared with Stop `0x03` and CustomHalt `0x27`); byte-writes `0x00` to
  `HALTCNT` (`0x04000301`); returns with `bx lr`.
- Wakes when `(IE & IF) != 0`. `CPSR.I` and `IME` are ignored: Halt proceeds
  and wakes even with interrupts disabled at either level **[F]**.
- If an enabled interrupt is already pending, it returns immediately
  (measured ~72 cycles) **[F]**.
- It does not acknowledge the interrupt; the `IF` bit remains set. It does
  not poll or clear `0x03007FF8` **[F]**.
- With no `IE` source enabled, the CPU may remain halted indefinitely
  **[F]**.
- No parameters and no return value. GBATEK says GBA preserves all registers;
  the GBA BIOS Reference says `r2` and `ip`/`r12` are clobbered. This is a
  source conflict; do not treat either as hardware-qualified.

**Gamebloke implications:**

- **[I]** The core already models `GBL_MACHINE_POWER_HALTED` and wakes on
  `IF & IE` independent of `IME`/`CPSR.I` (`gbl_cpu_wait_halted`), matching the
  documented wake condition. Map the SWI onto that state.
- **[I]** `HALTCNT` (`0x04000301`) is currently unmodeled: writes fall
  through `GBL_BUS_OUTCOME_IO_UNIMPLEMENTED`. Implement `Halt` by setting the
  machine power state in the HLE unit, or add `HALTCNT` semantics separately.
  Do not silently make `HALTCNT` writable as a side effect.
- **[I]** If the interrupt is already pending, the HLE unit should not enter
  HALT; it should return to the next instruction, and the next boundary will
  take the IRQ if `IME`/`CPSR.I` allow.
- **[R]** Preserve all registers (or document `r2=0`) as a project-selected
  choice; the sources disagree.

### 4. SWI `0x0C` `CpuFastSet`

**Encoding.** Thumb `DF0C` / ARM `EF0C0000` **[F]**.

**Semantics** **[F]** (GBATEK BIOS Memory Copy; GBA BIOS Reference SWI 0x0C,
hardware-verified):

| Register | Meaning |
|---|---|
| `r0` | source address, word-aligned; in fill mode, the single word replicated |
| `r1` | destination address, word-aligned |
| `r2` | bits 0-20 = word count; bit 24 = `0` copy / `1` fill; **no bit 26 datasize bit** — unit size is always 32-bit |

- Operation is 32-byte blocks (`LDMIA`/`STMIA` eight words). Copy loads eight
  words and stores eight; fill loads one word and replicates it **[F]**.
- **GBA rounds the length up to a multiple of 8 words** **[F]**. A count of
  12 wrote exactly 16 words; the routine can overwrite up to 7 words beyond
  the requested destination and, in copy mode, read up to 7 words beyond the
  source **[F]**.
- Count `0` aborts; the source below `0x02000000` is rejected; the
  destination is untouched on abort; a source of `0x100` returned in 86
  cycles **[F]** (GBA BIOS Reference). GBATEK says both `CpuSet` and
  `CpuFastSet` silently reject if the source start or end reaches the BIOS
  area **[F]**.
- Misalignment: addresses are effectively force-aligned; the low two bits are
  ignored by `LDM`/`STM` **[F]**.
- No return value; destination memory is modified **[F]**.
- Register effects conflict: one section says `r2, r3, ip` are destroyed; the
  hardware audit says `r0/r1` advance past their end addresses, `r3` contains
  garbage (observed `0x0F080000`), `r2` is preserved, and `r4-r12, r13, CPSR`
  are bit-identical **[F]** (GBA BIOS Reference). Do not treat the garbage
  value as specified.
- Measured cycles (secondary): copy EWRAM→EWRAM `n=8` 196, `n=64` 917,
  `n=256` 3389; fill `n=64` 532; IWRAM→IWRAM `n=64` 277; copy `n=12` 299
  **[F]** (GBA BIOS Reference). These are hardware measurements, not a model
  the one-cycle bus can reproduce without calibration.

**Gamebloke implications:**

- **[I]** `CpuFastSet` must **not** reuse the existing `CpuSet` control decode.
  `CpuSet` treats bit 26 as the 16/32-bit selector and copies exactly `count`
  units; `CpuFastSet` ignores bit 26, is always 32-bit, and rounds `count` up
  to 8-word blocks.
- **[I]** The guard should evaluate the **rounded** source span (start and
  end) because the routine reads past the requested count in copy mode. The
  existing `CpuSet` guard checks start and end; reuse that shape with the
  rounded span.
- **[I]** Reproduce the overshoot (write up to 7 words past the destination)
  to match the documented GBA behavior; document that the existing bus
  projector no-ops I/O/BIOS/unmapped destinations. If a destination end is
  near a region boundary, the per-lane projector decides the outcome.
- **[R]** For the milestone contract, state: advance `r0/r1` to the rounded
  end addresses, preserve `r2`, and either preserve `r3` or set a documented
  project-selected value. Do not claim the observed garbage is specified.
- **[R]** Charge a project-selected cost (for example dispatch + per-word or
  per-block cycles); label it project-selected, not hardware.

### 5. SWI encoding and BIOS-state summary

| Service | Thumb | ARM | Entry |
|---|---|---|---|
| `Halt` `0x02` | `DF02` | `EF020000` | `0x1A0` |
| `IntrWait` `0x04` | `DF04` | `EF040000` | `0x330` |
| `VBlankIntrWait` `0x05` | `DF05` | `EF050000` | `0x328` |
| `CpuFastSet` `0x0C` | `DF0C` | `EF0C0000` | `0xBC4` |

**BIOS-state flags and registers** **[F]** (GBATEK):

| Location | Meaning |
|---|---|
| `0x03007FF8` (16-bit) | `IntrWait`/`VBlankIntrWait` check flag; user handler ORs serviced bits |
| `0x03007FFC` (32-bit) | user IRQ handler pointer (ARM code) |
| `0x04000301` (byte) | `HALTCNT`; `0x00` = Halt |
| `0x04000200` (16-bit) | `IE` interrupt enable |
| `0x04000202` (16-bit) | `IF` interrupt flags; write `1` to acknowledge |
| `0x04000208` (16-bit) | `IME` master enable |
| `0x04000004` bit 3 | `DISPSTAT` VBlank IRQ enable |

**ARM vs Thumb dispatch rule** **[F]**: ARM `SWI` interprets only the upper 8
bits of the 24-bit comment, so `EF050000` is service 5 and `EF000005` is
service 0. Thumb uses the 8-bit immediate. The existing decoder already
implements both (`src/cpu.c`: Thumb `DF00`, ARM `(opcode >> 16) & 0xFF`).

## Feature Dependencies

```text
IRQ trampoline (0x128 dispatcher + return trap)
    ├──requires──> IRQ exception-entry interception (replace no-bios-irq stop)
    ├──requires──> IRQ-mode register banking + SPSR/CPSR restore
    ├──requires──> handler pointer read at 0x03007FFC
    └──optionally requires──> BIOS-default SP_irq/SP_svc initialization

VBlankIntrWait (0x05)
    ├──requires──> IntrWait (0x04) core logic
    ├──requires──> IRQ trampoline (guest handler must run and write 0x03007FF8)
    ├──requires──> HALT wait state (wake on IE&IF)
    └──requires──> IME write + flag-word read/clear

IntrWait (0x04)
    ├──requires──> IRQ trampoline
    ├──requires──> HALT wait state
    └──requires──> 0x03007FF8 read/modify/write

Halt (0x02)
    ├──requires──> existing GBL_MACHINE_POWER_HALTED + wake path
    └──requires──> return-PC handling (do not fetch before halt)

CpuFastSet (0x0C)
    ├──requires──> existing bus projection helpers (CpuSet pattern)
    └──requires──> guard/round-up policy (independent of IRQ)

All services
    ├──require──> closed registry + profile + result contract extension
    ├──require──> semantic tests + refusal/negative controls
    └──require──> evidence labels (secondary-source identity, project-selected timing)

Visible RetroArch session
    ├──requires──> IRQ trampoline + (likely) VBlankIntrWait to let the game loop run
    └──requires──> existing Libretro adapter/frame/input path
```

### Dependency notes

- **`IntrWait`/`VBlankIntrWait` require the IRQ trampoline:** the wait checks
  `0x03007FF8`, which only the guest IRQ handler writes. Implementing the
  waits without the trampoline would hang or require synthesizing the flag
  word, which is an anti-feature.
- **`VBlankIntrWait` requires `IntrWait`:** it is a two-instruction wrapper
  (`r0=1`, `r1=1`, fall through). Do not duplicate.
- **`Halt` is independent of the trampoline:** it only needs the existing
  power state and wake path. But after wake, an IRQ may be taken, so the
  route still needs the trampoline.
- **`CpuFastSet` is independent:** it is a memory service and can be built
  and tested without the IRQ path. It depends on the `CpuSet` bus-projection
  pattern and guard conventions.
- **The IRQ trampoline is the critical path:** it is the highest-complexity
  item and gates the waits and the visible session. Plan it as its own phase
  or the first plan in the HLE phase.

## MVP Definition

### Launch With (v15.0)

- [ ] Closed-registry extension and profile/result contract for the four
      SWIs plus the IRQ capability, with unknown/duplicate/empty refusal.
- [ ] IRQ trampoline with save/restore, handler-pointer read, ARM entry,
      return trap, and a named invalid-pointer guard.
- [ ] `IntrWait`/`VBlankIntrWait` machine wait state on `0x03007FF8`, with
      `IME=1` and flag clear on return.
- [ ] `Halt` mapped to the existing HALT state, wake on `IE&IF`.
- [ ] `CpuFastSet` 32-bit block copy/fill with count mask, fill bit,
      8-word round-up, source guard, and deterministic memory effects.
- [ ] Semantic tests with positive and negative controls for each service;
      owned synthetic ROMs in public CI.
- [ ] Evidence ceiling text and explicit non-claims; Golden Sun replay stays
      local/private.

### Add After Validation (v15.x)

- [ ] Exact BIOS flag-word helper behavior (IME window, XOR-clear, Z flag)
      and the `r0=0` immediate-return path.
- [ ] BIOS-default stack initialization, if the replay shows the game relies
      on `SP_irq`/`SP_svc`.
- [ ] `CpuFastSet` overshoot/register-effect fidelity and cycle
      characterization.
- [ ] `HALTCNT` as a guest-writable register.

### Future Consideration (v16+)

- [ ] Nested IRQ support and handler chaining.
- [ ] SVC/System-mode modeling for SWI calls.
- [ ] The rest of the BIOS SWI table (math, decompression, sound, affine)
      only when a route stop names them.

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---|---|---|---|
| IRQ trampoline + return trap | HIGH (gates the route) | HIGH | P1 |
| `IntrWait` / `VBlankIntrWait` | HIGH (game loop sync) | HIGH | P1 |
| `Halt` | MEDIUM (power/wake) | LOW | P1 |
| `CpuFastSet` | MEDIUM (likely next stop) | MEDIUM | P1 |
| Registry/profile/result extension | HIGH (evidence integrity) | MEDIUM | P1 |
| Semantic tests + negative controls | HIGH (trustworthy evidence) | MEDIUM | P1 |
| Exact flag-word helper / `r0=0` quirk | LOW | MEDIUM | P2 |
| BIOS-default stack init | MEDIUM (only if needed) | MEDIUM | P2 |
| `CpuFastSet` overshoot/register fidelity | LOW | MEDIUM | P2 |
| `HALTCNT` register | LOW | MEDIUM | P3 |
| Nested IRQ / SVC-mode modeling | LOW | HIGH | P3 |

## Competitor Feature Analysis

| Feature | mGBA | VBA-M | NanoBoyAdvance / ares | Gamebloke v15.0 plan |
|---|---|---|---|---|
| IRQ dispatcher | Real BIOS when present; HLE BIOS ARM stub otherwise | C HLE | Requires real BIOS | Original HLE dispatcher with return trap; no BIOS bytes |
| `VBlankIntrWait`/`IntrWait` | HLE/BIOS stub | C HLE | Real BIOS | HLE wait on `0x03007FF8`; guest handler must write it |
| `Halt` | HLE/BIOS stub | C HLE | Real BIOS | Map to existing HALT state; no `HALTCNT` side effect |
| `CpuFastSet` | HLE/BIOS stub | C HLE | Real BIOS | Original 32-bit block copy with 8-word round-up |
| Identity/evidence | Implementation-defined | Implementation-defined | Implementation-defined | Secondary-source-qualified; project-selected timing; no BIOS equivalence |

These are comparison points, not sources of implementation. Do not copy their
code or treat their behavior as hardware proof.

## Integration With Existing Gamebloke Contracts

These are project observations from the current tree, not external research:

- **[F]** `contracts/hle-services.json` is the closed authority; it currently
  has one entry (`cpuset`, `swi: 11`, `DF0B`/`EF0B0000`).
- **[F]** `cmake/CheckHleServices.cmake` pins `swi == 11` and the exact
  `cpuset` encodings, and pins the identity sources. Adding services requires
  a deliberate validator/contract change, not a side effect.
- **[F]** `profiles/agb-hle.json` declares `bios_provider: hle:cpuset` and
  `hle.services: ["cpuset"]`; `cmake/CheckProfile.cmake` closes the provider
  grammar against the registry and requires the narrative doc to name exactly
  the profile's service set.
- **[F]** `src/hle_services.h` is a hand-maintained mirror of the registry
  (`X(name, swi, mask_bit)`); `include/gamebloke/gamebloke.h` defines
  `GBL_HLE_SERVICE_*` mask bits. Both must change together.
- **[F]** The IRQ path currently schedules `GBL_EXCEPTION_IRQ` and stops
  `GBL_CPU_STOP_IRQ_NO_BIOS` after entry, before vector fetch
  (`src/cpu.c`); the profile records
  `no_bios_irq_stop: after-entry-before-vector-fetch`.
- **[F]** `HALTCNT` (`0x04000301`) is not a modeled I/O register; writes fall
  through `GBL_BUS_OUTCOME_IO_UNIMPLEMENTED` (`src/bus.c`).
- **[F]** The existing HLE unit path (`gbl_cpu_dispatch_swi`,
  `gbl_cpu_hle_swi_execute`) handles one unit and then a trailing fetch. The
  IRQ trampoline needs a different mechanism because the guest handler runs
  for many instructions.

**Recommended contract shape [R]:** add an explicit `kind` to each registry
entry (`"swi"` with a number/encodings, or `"exception"` with a vector) and
bump the schema to `gamebloke.hle-services/2`, or keep SWI services in the
existing file and add a separate `hle.irq` capability to the profile. Do not
invent a fake SWI number for the trampoline. This is a requirements-level
decision.

## Open Questions / Research Flags

1. **[U]** Does Golden Sun install a valid IRQ handler pointer at
   `0x03007FFC` before enabling IRQs, and does it set `SP_irq`? The v14 replay
   stopped at IRQ entry before the handler ran. A local trace of the IWRAM
   words before the stop would answer this without changing the profile.
2. **[U]** Does Golden Sun's handler write `0x03007FF8`? If not,
   `VBlankIntrWait` will hang; the milestone must record that rather than
   synthesize the write.
3. **[U]** Is the next stop after the IRQ trampoline one of the named SWIs,
   or a different BIOS service (e.g., `LZ77`, `Div`, `Sqrt`, `BgAffineSet`)?
   The bounded rule is: implement the named batch, replay, record the next
   stop, and stop.
4. **[U]** What `SP_irq`/`SP_svc` values exist at the stop? This decides
   whether a `hle.bios_stack_init` policy is needed.
5. **[U]** Primary-source identity for the service names and parameter roles.
   GBATEK and the GBA BIOS Reference agree, but neither is Nintendo's AGB
   System Call Reference. Keep `identity_basis:
   secondary-source-qualified`.
6. **[U]** Exact cycle costs for the waits and `CpuFastSet`. The measured
   numbers are secondary and bus-dependent; do not gate on them.

## Sources

- GBATEK, GBA Interrupt Control:
  <https://www.problemkaputt.de/gbatek-gba-interrupt-control.htm>
- GBATEK, BIOS Halt Functions:
  <https://problemkaputt.de/gbatek-bios-halt-functions.htm>
- GBATEK, BIOS Memory Copy:
  <https://problemkaputt.de/gbatek-bios-memory-copy.htm>
- GBATEK, BIOS Functions:
  <https://problemkaputt.de/gbatek-bios-functions.htm>
- GBA BIOS Reference, IRQ Dispatcher / Boot / IWRAM:
  <https://retrointernals.github.io/gba-bios-reference/10_irq_boot_and_iwram/>
- GBA BIOS Reference, SWI 0x02 Halt:
  <https://retrointernals.github.io/gba-bios-reference/swi_02_halt/>
- GBA BIOS Reference, SWI 0x04 IntrWait:
  <https://retrointernals.github.io/gba-bios-reference/swi_04_intrwait/>
- GBA BIOS Reference, SWI 0x05 VBlankIntrWait:
  <https://retrointernals.github.io/gba-bios-reference/swi_05_vblankintrwait/>
- GBA BIOS Reference, SWI 0x0C CpuFastSet:
  <https://retrointernals.github.io/gba-bios-reference/swi_0C_CpuFastSet/>
- Tonc, SWI calls: <https://www.coranac.com/tonc/text/swi.htm>
- ARM7TDMI Technical Reference Manual:
  <https://documentation-service.arm.com/static/5e8e1323fd977155116a3129>
- Nintendo AGB Programming Manual (third-party-hosted copy):
  <https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf>
- Project contracts and code: `contracts/hle-services.json`,
  `profiles/agb-hle.json`, `cmake/CheckHleServices.cmake`,
  `cmake/CheckProfile.cmake`, `src/cpu.c`, `src/bus.c`, `src/hle_services.h`
- Project evidence: `docs/evidence-contract.md`,
  `docs/v14.0-evidence-ceiling.md`,
  `.planning/workstreams/bios-less-service-path/milestones/v14.0-phases/48-golden-sun-route-replay-local-private/48-REPLAY.md`

---

*Feature research for: v15.0 First Visible Session HLE batch*
*Researched: 2026-12-09*
