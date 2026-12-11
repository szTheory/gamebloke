# Project Research Summary

**Project:** Gamebloke
**Domain:** Deterministic GBA emulator core — bounded BIOS HLE batch plus host presentation
**Researched:** 2026-12-09
**Confidence:** MEDIUM overall (HIGH for existing code paths and repository facts; MEDIUM for HLE service semantics; LOW for any hardware-equivalence or playability claim)

## Executive Summary

Gamebloke is a C17 GBA emulator built around one canonical machine with decode-time
HLE dispatch, a profile-derived service mask, and an evidence contract that states
exactly what each result proves. v15.0 "First Visible Session" is not a general
compatibility push. It is a bounded batch of four authored BIOS services plus the
IRQ trampoline, aimed at moving the local Golden Sun replay past the current
`no-bios-irq` stop, followed by a real RetroArch session that produces a fresh
valid frame and a guest-visible input response. Everything else in the milestone
(post-fix re-profile, jsmolka pass counts, libfuturo adapter) is a local,
characterization-only or proof-only lane.

The research converges on one approach: extend the existing closed registry and
mask plumbing, implement the IRQ trampoline as an asynchronous HLE unit with a
return sentinel (not a synthetic BIOS code page, not a second core), map `Halt`
onto the existing HALT power state, implement `IntrWait`/`VBlankIntrWait` as a
flag-word wait that lets the guest IRQ handler run, and give `CpuFastSet` its own
planner because its decode differs from `CpuSet`. No new runtime dependency is
needed. The Libretro adapter only needs a runtime `gamebloke_hle` core option,
a mask install after load, and a re-apply after every reset.

The dominant risks are semantic, not technological. The trampoline must reproduce
the BIOS dispatcher's narrow contract: save `{r0-r3,r12,lr}`, call the handler,
restore, return. It must not acknowledge `IF` and must not write the `0x03007FF8`
flag word — the guest handler owns both. Direct-start leaves `SP_irq = 0`, so an
explicit project-selected BIOS boot state is required before the first handler
entry. `CpuFastSet` must not inherit `CpuSet`'s bit-26 decode, count semantics, or
`r3=0x170` register effect. Finally, a delivered frame is not a fresh valid frame,
and local Golden Sun progress is not a compatibility claim; the milestone must
record the next stop honestly rather than synthesize success.

## Key Findings

### Recommended Stack

No new runtime dependency for the canonical core, runner, Libretro module, or
public API. All four new capability lanes stay local/owner and out of public CI.
The core remains C17 / CMake 3.25 / Ninja with the existing `gamebloke::api` v1
and Libretro API v1 module.

**Core technologies:**
- **Existing C17 core + `agb-hle` profile** — the HLE batch is core work with no
  new library; the profile and closed registry are the integration seam.
- **RetroArch 1.22.2** — current stable (2025-11-20); the installed macOS app is
  1.22.2 and contains the bounded `--max-frames`, `--max-frames-ss`,
  `--max-frames-ss-path`, and `--log-file` options. `--frames` is netplay, not
  `--max-frames`.
- **Python 3.8+ standard library** — gate logic, `zlib` PNG decode, jsmolka count
  table; no new package.
- **macOS `sample(1)`** — post-fix 1 ms profile attribution; characterization
  only, no benchmark library.
- **Optional pinned Ubuntu 26.04 container (Xvfb + xdotool + Mesa llvmpipe)** —
  automated RetroArch input/screenshot proof; local only, never CI.
- **libfuturo header as read-only reference** at commit
  `3ff0daeef9fb5cb3610649dc8b07a9393e1a8c02` (Apache-2.0, experimental) — target
  `LF_VIDEO_RGB24`; no link, no vendored header, no GBA profile.

**Blocking stack detail:** the Phase 21 archive is absent from `main`, so
`sh scripts/check-installed-consumer.sh --archive-preflight` fails. Restore
`.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/`
from branch `gsd/v4.0-audio` (commit `a72dd49c`) or bind the prototype test to the
tracked literals in `examples/installed-consumer/consumer.c` and the archived
manifest. Do not add a dependency to solve this.

### Expected Features

Table stakes here means table stakes **for this milestone**, not for a
general-purpose GBA emulator.

**Must have (v15.0):**
- **IRQ trampoline** — save `{r0-r3,r12,lr}`, load the handler at `0x03007FFC`,
  run it in IRQ mode/ARM state, return via a sentinel trap. This is the actual
  named blocker and the highest-complexity item.
- **`IntrWait` (0x04) and `VBlankIntrWait` (0x05)** — force `IME=1`, wait on the
  16-bit flag word at `0x03007FF8`, clear matched bits on return. `VBlankIntrWait`
  is a thin `IntrWait(1, 1)` wrapper.
- **`Halt` (0x02)** — map to the existing `GBL_MACHINE_POWER_HALTED` state; wake
  on `(IE & IF) != 0` independent of `IME` and `CPSR.I`; return immediately if an
  interrupt is already pending; do not clear `IF`.
- **`CpuFastSet` (0x0C)** — always 32-bit, `count = r2 & 0x1FFFFF`, fill bit 24,
  no bit-26 datasize, GBA rounds the count up to 8-word blocks (up to 7 words of
  overshoot), source guard below `0x02000000`.
- **Closed-registry/schema extension** — explicit `kind` (`swi` vs `irq`), schema
  bump to `gamebloke.hle-services/2`, mask bits appended, profile v2, runner
  provider-list parser, evidence labels.
- **Semantic tests and negative controls** — per-service owned synthetic ROMs in
  public CI; mask-0 byte-identical control; unknown/invalid inputs stop with named
  reasons.

**Should have (valuable, not required):**
- Exact `0x358` flag-word helper behavior (IME window, XOR-clear, Z flag) and the
  `r0=0` first-iteration ROM-store quirk.
- BIOS-default stack initialization, if the replay shows the game relies on it
  (this is promoted to a P50 requirement in the recommended design).
- `CpuFastSet` overshoot/register-effect fidelity and cycle characterization.

**Defer (v15.x / v16+):**
- `HALTCNT` as a guest-writable register; nested IRQ support; SVC/System-mode
  modeling; the rest of the BIOS SWI table.

**Anti-features (do not build):** executing or bundling Nintendo BIOS bytes;
copying mGBA/VBA-M/emibios HLE code; synthesizing writes to `0x03007FF8` on the
guest's behalf; auto-installing a default IRQ handler; forcing the trampoline into
a fake SWI registry entry; using the owner BIOS as a behavioral oracle; claiming
compatibility or playability from local progress.

### Architecture Approach

The existing machine already has every seam the batch needs. The IRQ path samples
IF, IE, IME, and CPSR.I at an instruction boundary, schedules `GBL_EXCEPTION_IRQ`, and
deliberately stops with `GBL_CPU_STOP_IRQ_NO_BIOS` after exception entry and before
vector fetch. The HLE path must replace only that stop when the IRQ capability is
enabled; mask 0 must remain byte-identical.

**Major components:**
1. **`src/cpu.c`** — decode/execute, exception planning, HLE unit planning and
   execution, IRQ eligibility/entry, HALT wait. Add a per-service SWI planner
   dispatch (the current code hardcodes the CpuSet planner for every registered
   service), the asynchronous IRQ entry unit, sentinel return handling, and wait
   completion.
2. **`src/machine.c`** — master-cycle path, IF/IE/IME, power state, PPU/DMA/audio,
   and the HLE mask setter. Only `MASK_ALL`, reset behavior, and any IF/IE/IME
   helpers change.
3. **`runner/run.c` + `runner/result.c`** — profile-to-provider-to-mask mapping
   and result serialization. Replace the exact `hle:cpuset` string compare with a
   bounded comma-list parser; unknown names refuse the run.
4. **`contracts/hle-services.json` + `cmake/CheckHleServices.cmake`** — closed
   registry and parity gate. Extend, never relax.
5. **`profiles/agb-hle.json` + `docs/profile-agb-hle.md`** — profile v2 with the
   full provider/service list; update the narrative and evidence pins together.
6. **`adapters/libretro/gamebloke_libretro.c` + `.info`** — add one runtime core
   option, install the mask after load, re-apply after every reset. No second
   module build.

**Key patterns:** plan at decode, execute at commit; one wait path and one IRQ
path; host configuration is a mask, never a core fork; every new branch is gated
on the mask so mask 0 stays byte-identical.

### Critical Pitfalls

1. **One planner for all services** — `gbl_cpu_dispatch_swi` unconditionally calls
   `gbl_cpu_hle_plan_cpuset`, so adding `CpuFastSet` or the wait services without a
   per-service planner runs CpuSet count/bit-26/`r3=0x170` semantics on the wrong
   service. Add an operation tag and a per-service planner/executor; keep CpuSet
   byte-identical.
2. **Trampoline acknowledges `IF` or writes `0x03007FF8`** — that is not what the
   BIOS does. The guest handler owns both. The synthetic test handler must read
   `IF`, ack exactly the serviced bits, and OR them into `0x03007FF8`.
3. **`IntrWait` waits on `IF & IE` or suppresses the handler** — the wait condition
   is the `0x03007FF8` flag word, and the handler must run during the wait. Do not
   set `CPSR.I=1` for the wait and do not set `IE`; force `IME=1` only.
4. **Direct-start leaves `SP_irq = 0`** — the frame push would write to
   `0xFFFFFFxx`. Add an explicit project-selected BIOS boot state before the first
   handler entry; keep the frame push.
5. **`CpuFastSet` reuses the CpuSet decode** — wrong unit size, no 8-word rounding,
   wrong guard span, wrong register effects. Give it its own plan fields and use
   the rounded, 32-bit-wrapped source span.
6. **The adapter never installs the HLE mask, and reset clears it** — a visible
   session needs the core option, install after load, and re-apply after reset.
7. **"Frame delivered" is not "valid frame"** — the adapter can deliver stale
   pixels; add a per-run epoch/capture observation and define input response as a
   guest-visible change with a no-input control.

## Research Conflict Resolution: IRQ Trampoline Contract (authoritative)

The four files disagree in one load-bearing place, and the roadmapper must not
inherit both versions.

**The disagreement.** `ARCHITECTURE.md` section 2, step 4 proposes that the HLE
trampoline compute `pending = IF & IE & 0x3FFF`, write it to `0x03007FF8`, and
acknowledge it by writing `pending` to `0x04000202` (`ARCHITECTURE.md:165-166`).
`FEATURES.md` and `PITFALLS.md` both state the opposite: the BIOS dispatcher never
reads or acknowledges `REG_IF` and never touches `0x03007FF8`; the user handler
does both (`FEATURES.md:126-137`, `PITFALLS.md:33`, `PITFALLS.md:73-95`).

**Resolution: favor FEATURES.md and PITFALLS.md.** Three independent checks
support them:
- The quoted dispatcher listing is six instructions
  (`stmfd`, `mov`, `add`, `ldr`, `ldmfd`, `subs`) and contains no `IF` or flag-word
  access at all. A trampoline that adds those writes is not reproducing the listed
  code.
- The two documents cite the same two secondary sources (GBATEK and the GBA BIOS
  Reference) and agree on the division of responsibility; the ARCHITECTURE step is
  the only contrary claim and supplies no source for it.
- The current repository has no code or contract that writes `0x03007FF8` or acks
  `IF` on the guest's behalf; the proposed write would be new, unrequested
  behavior rather than an extension of an existing pattern.

No contrary primary evidence was found. The ARM7TDMI TRM and the AGB Programming
Manual establish exception entry/return and the IWRAM map; neither authorizes the
trampoline to service interrupts. Service identity remains
`secondary-source-qualified`.

### Recommended trampoline contract

**Entry (asynchronous HLE unit, no retired guest instruction):**
1. Trigger only when the IRQ HLE bit is set and a boundary IRQ is accepted
   (`IF & IE != 0`, `IME = 1`, `CPSR.I = 0`). With the bit clear, keep the current
   `GBL_CPU_STOP_IRQ_NO_BIOS` path byte-identical.
2. Charge the project-selected entry cost exactly once through `gbl_bus_internal`.
3. Enter IRQ mode: `SPSR_irq = CPSR`, `CPSR.I = 1`, `CPSR.T = 0` (ARM state).
4. Save **`{r0-r3, r12, lr}`** (24 bytes) to the IRQ stack via the normal bus write
   path. These are real guest-visible writes. Do **not** save `r4-r11`; the BIOS
   does not, and a handler that uses them must preserve them itself.
5. Preserve the interrupted return address (`next + 4`) in the pushed frame, and
   set `LR_irq` to the HLE return sentinel for the handler. Never derive the resume
   address from the sentinel value.
6. Read the handler pointer at `0x03007FFC`. Validate it: word-align, force ARM
   state (ignore bit 0; do not switch to Thumb), and require a fetchable region
   (EWRAM, IWRAM, or ROM). Zero, BIOS/unused, I/O, unaligned, or unmapped pointers
   are a named terminal HLE stop with a distinct reason — never a jump to `0x0`.
7. Jump to the handler in IRQ mode with the IRQ stack. Record
   `irq_observation.entered` and the entry cycle.

**The trampoline must NOT:**
- Read or acknowledge `REG_IF` (`0x04000202`). No `IF` write of any kind.
- Write `0x03007FF8`. No flag-word synthesis on the guest's behalf.
- Set `IME`, set `IE`, or otherwise service the interrupt. `IntrWait` alone forces
  `IME = 1`; the trampoline does not.
- Install a default handler or emulate the BIOS default pointer.
- Clear `IF` on wake or perform per-frame handler work.

**Return (sentinel epilogue):**
- The handler returns with `BX LR`, `POP {pc}`, `LDMFD sp!, {...,pc}`, or
  `SUBS PC, LR, #4`. The sentinel check must accept both `sentinel` and
  `sentinel - 4`.
- Choose a readable, word-aligned sentinel in a reserved region so the handler's
  return branch refill succeeds; do not place it outside the bus map, where the
  refill faults before the top-of-loop check.
- On interception: pop `{r0-r3,r12,lr}`, restore `CPSR` from `SPSR_irq`, set
  `PC = popped LR - 4` (the interrupted instruction), clear the pipeline, and
  clear the active flag. Gate every sentinel check on the IRQ HLE bit and the
  active trampoline state.
- Nested/re-entrant IRQs: either refuse a second entry with a named terminal stop
  or implement a small bounded trampoline stack. A single boolean plus one
  sentinel is not sufficient if the handler re-enables IRQs.

**`SP_irq = 0` under direct-start:**
- The machine resets every register bank to zero. The BIOS boot routine sets
  `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, and `SP_usr=0x03007F00`. Without this,
  the trampoline push writes to unmapped `0xFFFFFFE8..0xFFFFFFFC`.
- Add an explicit `agb-hle` boot-state section: `SP_irq=0x03007FA0`,
  `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, and an explicit
  `0x03007FFC` policy (zero means "no handler installed", a named stop).
- Apply it exactly once, after reset and ROM load, before the first guest
  instruction, when the HLE mask is installed. Re-apply after every reset,
  including the Libretro adapter's `retro_reset`, which clears the mask.
- Label it `project-selected` BIOS-boot emulation, not BIOS equivalence. Keep the
  frame push; do not skip it to dodge the stack problem.
- Test the actual `SP_irq` inside the handler and the interrupted registers after
  return. Add a control with the boot state disabled that must fail visibly.

### Corollary conflict: `IntrWait` and `CPSR.I`

`ARCHITECTURE.md` section 3 recommends setting `CPSR.I = 1` during the wait and
states the user IRQ handler does not run; `PITFALLS.md` CP-3 and `FEATURES.md`
require the handler to run and the wait to observe the flag word. Resolve in favor
of FEATURES/PITFALLS:

- Preserve the caller's `CPSR.I`; do not change it for the wait.
- Do not set `IE`; the caller must have enabled the source.
- Force `IME = 1` only.
- If `r0 != 0`, clear `flag_word & r1` at `0x03007FF8` (16-bit access).
- If `r0 == 0` and `flag_word & r1 != 0`, clear those bits and return immediately.
- Otherwise set `HALTED` and let normal boundary IRQ sampling run. The trampoline
  runs the guest handler, which acks `IF` and updates `0x03007FF8`, then returns.
- Insert the wait-completion check after IRQ sampling/handler return and before
  decode: if the flag word matches, clear those bits, clear the wait state, and
  continue; otherwise halt again.
- If the caller had `CPSR.I = 1`, the IRQ cannot be taken and the wait ends in the
  bounded timeout — matching the hardware hang rather than hiding it.

This keeps the milestone's evidence honest: a handler that acks `IF` but never
writes `0x03007FF8` leaves `IntrWait` waiting, exactly as hardware does.

## Implications for Roadmap

Six phases (P50-P55), continuing the v14.0 lineage. They match the pitfall-to-phase
map and group the batch so each phase has one testable contract.

### Phase 50: Contract, Registry, Profile, and HLE Boot State
**Rationale:** The registry/mask is the shared seam and every later phase depends
on it. The boot-state decision (`SP_irq`) must exist before the trampoline can push
a frame. This phase changes no runtime behavior.
**Delivers:** schema `gamebloke.hle-services/2` with `kind` (`swi` | `irq`); closed
set `cpuset`, `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, `irq`; appended
mask bits and `MASK_ALL`; bounded runner provider-list parser with unknown/empty/
duplicate refusal; `agb-hle` profile v2 plus narrative; boot-state section applied
once after reset+load; per-service pins and negative controls; mask-0 byte-identical
control.
**Addresses:** closed-registry extension, ARM/Thumb encoding dispatch, evidence
labels, per-service planner identity.
**Avoids:** CP-1 (planner leak), CP-4 (boot state), MP-1 (gate relaxation), MP-2
(profile drift), MP-3 (mask/parser), MP-4 (encoding/return).

### Phase 51: IRQ Trampoline
**Rationale:** This is the actual named `no-bios-irq` blocker and the highest-risk
item. The waits and the visible session cannot work until the guest handler runs.
**Delivers:** `GBL_CPU_UNIT_HLE_IRQ` entry; frame push/pop; handler-pointer
validation and named refusals; readable sentinel return; SPSR/CPSR restore; the
authoritative contract above; tests for all four return forms, zero/BIOS/unaligned/
ROM/IWRAM/Thumb-bit pointers, nested policy, trace/instruction-count stability, and
the mask-0 negative control.
**Addresses:** IRQ trampoline, handler-pointer guard, evidence observation.
**Avoids:** CP-2 (IF/flag-word write), CP-5 (sentinel/return), CP-6 (pointer),
MP-8 (trace/counts), MP-9 (nesting), MP-7 (cycle accounting).

### Phase 52: Halt and IntrWait/VBlankIntrWait
**Rationale:** Once IRQs work, the wait services are the game's next likely calls.
Their semantics depend on the trampoline and the flag word.
**Delivers:** per-service SWI planner dispatch; `Halt` mapped to the existing
HALTED state with immediate-pending return and `IF` preserved; `IntrWait` flag-word
wait state that lets the handler run; `VBlankIntrWait` as `IntrWait(1, 1)`; the
`IME`/`IE`/`CPSR.I` policy above; completion check after handler return; deadlock
and budget tests; a handler that increments a memory counter and ORs the flag word.
**Addresses:** `Halt`, `IntrWait`, `VBlankIntrWait`, wait accounting.
**Avoids:** CP-3 (wait condition/handler suppression), CP-9 (Halt no-op/wrong wake),
MP-5 (shared register effects), MP-7 (double-counted cycles).

### Phase 53: CpuFastSet and Runner/Result/Evidence Integration
**Rationale:** `CpuFastSet` is independent of the IRQ path and can land in parallel
with P52. Integration and evidence must be in place before the replay and the
visible session.
**Delivers:** dedicated `CpuFastSet` plan/executor (word count, fill bit, ignore
bit 26, rounded count, rounded 32-bit-wrapped source guard, zero-count abort,
per-service register policy, preflight charge); provider list through runner/result;
owned synthetic service ROMs; `contracts/hle-evidence.json` rows; CI gates and
budgets; installed-consumer check.
**Addresses:** `CpuFastSet`, semantic tests, evidence contract.
**Avoids:** CP-7 (CpuSet decode reuse), CP-8 (guard span/width), MP-6 (guard
policy), MP-10 (count DoS), MP-5 (register effects).

### Phase 54: Visible RetroArch Session and Golden Sun Replay
**Rationale:** This is a human gate over the whole batch, not a separate core
feature. It depends on P51-P53 and must not be claimed from a headless consumer.
**Delivers:** `gamebloke_hle` core option (default `none`, value `agb-hle`) and
`core_options = "true"`; mask install after load; mask and boot state re-applied
after every reset; per-run frame epoch/capture-completeness observation; owned
synthetic input proof with a no-input control; owner-run RetroArch session on a
permitted host with a fresh 160-row frame and guest-visible input response; local
Golden Sun replay recording loader admission, next stop, frame validity, save
access, and presentation separately.
**Addresses:** real RetroArch session, valid frame, input response, Golden Sun
route replay.
**Avoids:** CP-10 (adapter mask/reset), CP-11 (stale frame/assumed input), CP-12
(visible-session rights), MP-14 (host policy/saves/commercial artifacts).

### Phase 55: Re-profile, jsmolka, libfuturo, and Close-out
**Rationale:** These lanes do not change the core and should not block the
critical path. All are local/characterization-only.
**Delivers:** post-fix re-profile with the existing phase41/43 harnesses and
`sample(1)`, bound to the exact fixture/build/profile and guest-work counters; no
threshold and no delta across different workloads; jsmolka pass-count lane
reporting "passed before a named profile stop" (ARM 91/234, Thumb 102/227, memory
13/13, derived from a source-bound table); libfuturo BGR555LE to RGB24 prototype
(stride 720, extent 115,200, same `expand5` as the Libretro adapter) validated
against the Phase 21 literals after restoring the archive; v15.0 evidence ceiling;
docs, gates, hygiene, audit; no tag or release.
**Addresses:** re-profile, jsmolka counts, libfuturo adapter, close-out.
**Avoids:** MP-11 (workload mismatch/speed tuning), MP-12 (jsmolka overclaim),
MP-13 (libfuturo format/input assumptions), CP-12 (evidence laundering).

### Phase Ordering Rationale

- **P50 first** because the registry, mask, provider parser, profile, and boot
  state are the shared seam. Without them every later phase would invent its own
  plumbing, and the boot state must exist before the first handler push.
- **P51 second** because the IRQ trampoline is the named blocker and gates both the
  wait services and any visible session. It is also the highest-complexity item,
  so it gets its own phase rather than being buried in the batch.
- **P52 after P51** because `IntrWait`/`VBlankIntrWait` depend on the guest handler
  running and writing the flag word. `Halt` is technically independent but shares
  the power-state and wait-accounting work, so it belongs here.
- **P53 parallel with P52** because `CpuFastSet` is a memory service with no IRQ
  dependency. Bundling it with runner/result/evidence integration keeps the
  evidence work adjacent to the last behavior change.
- **P54 last among behavior work** because it is a human gate over the whole batch.
  The adapter and replay are thin once the core is correct; the risk is claiming a
  stale frame or a local progress as a visible session.
- **P55 after integration** because the three lanes are independent, local-only,
  and must not delay the critical path. The Phase 21 archive restoration is a
  concrete prerequisite, not research.

### Research Flags

**Needs deeper research during planning:**
- **Phase 51 (IRQ trampoline):** the sentinel-return mechanism, handler-mode/stack
  choice, nested-IRQ policy, and pointer-validation rules are specification-based
  and project-selected. There is no primary source for the HLE design; plan for a
  design spike and a recorded decision.
- **Phase 52 (wait services):** the `CPSR.I`/`IE`/`IME` policy and the
  handler-runs-during-wait design need an explicit recorded decision and tests.
  Golden Sun's handler behavior is unverified.

**Standard patterns (skip research-phase):**
- **Phase 50:** the repo facts are read directly and the schema decision is
  straightforward; the risk is discipline, not unknown technology.
- **Phase 53:** `CpuFastSet` semantics are well documented in FEATURES.md; the work
  is careful implementation and boundary tests.
- **Phase 54:** STACK.md already covers RetroArch 1.22.2, the CLI options, and the
  Xvfb/xdotool lane. The open question is host availability and policy, which is an
  owner/ops confirmation, not research.
- **Phase 55:** STACK.md covers the harnesses and the libfuturo contract. The Phase
  21 archive restoration is a concrete task.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Repository and local tool facts read directly; no new runtime dependency. Upstream versions and the optional automated RetroArch lane are MEDIUM; hardware claims are LOW. |
| Features | MEDIUM | GBATEK and the GBA BIOS Reference agree on the bounded batch, but both are secondary/community sources; the AGB System Call Reference is unlocated. Service identity stays `secondary-source-qualified`. |
| Architecture | HIGH | Existing IRQ stop, HLE dispatch, mask plumbing, and Libretro adapter paths were read directly. The trampoline and wait designs are MEDIUM (project-selected). |
| Pitfalls | HIGH | The critical pitfalls are grounded in read code paths and the cited dispatcher semantics. Design mitigations are MEDIUM. |

**Overall confidence:** MEDIUM. The integration surface is well understood and the
code paths are verified; the uncertainty is in HLE semantics, Golden Sun's actual
handler behavior, and whether the batch produces a visible frame at all.

### Gaps to Address

- **Golden Sun handler pointer and `SP_irq` at the stop:** unverified. Trace the
  IWRAM words at `0x03007FFC` and the IRQ bank before the `no-bios-irq` stop,
  locally, without changing the profile. This decides whether the boot-state policy
  is sufficient and whether a handler is installed at all.
- **Does Golden Sun's handler write `0x03007FF8`?** Unverified. If it does not,
  `VBlankIntrWait` will hang; record that as the next stop rather than synthesize
  the write.
- **Next stop after the trampoline:** may be a different BIOS service (`LZ77`,
  `Div`, `Sqrt`, `BgAffineSet`) rather than one of the named SWIs. Bounded rule:
  implement the named batch, replay, record the next stop, stop.
- **`SP_irq`/`SP_svc` values at the stop:** decide whether the profile boot state
  is required or merely safe. Apply it before the first guest instruction so it
  cannot clobber guest-set stacks.
- **Primary-source identity:** the AGB System Call Reference remains unlocated.
  Keep the evidence ceiling explicit and do not upgrade the identity basis.
- **RetroArch host availability:** the managed macOS host denies LaunchServices.
  The owner session needs a permitted host, or the automated proof needs the pinned
  Ubuntu 26.04 container with Xvfb/xdotool/Mesa. Do not retry or bypass the denial.
- **Phase 21 archive absent from `main`:** restore the directory from
  `gsd/v4.0-audio` (commit `a72dd49c`) or bind the libfuturo validation to the
  tracked literals. This blocks the libfuturo lane, not the core batch.
- **Frame freshness:** the existing session report cannot distinguish stale pixels
  from a per-run complete capture. Add the epoch/capture observation before
  defining "valid frame"; a screenshot alone is not evidence.
- **Visible outcome is not guaranteed:** the batch may still stop on another
  service or a PPU mode before any frame. The milestone must report the next stop
  and keep presentation/playability as separate, `blocking-human` claims.

## Sources

### Primary (HIGH confidence)
- Repository, read directly: `.planning/PROJECT.md`, `.planning/ROADMAP.md`,
  `AGENTS.md`, `docs/verification.md`, `docs/evidence-contract.md`,
  `docs/profile-agb-hle.md`, `docs/v14.0-evidence-ceiling.md`,
  `docs/jsmolka-source-audit.md`, `include/gamebloke/gamebloke.h`,
  `src/cpu.c`, `src/machine.c`, `src/hle_services.h`, `runner/run.c`,
  `runner/result.c`, `adapters/libretro/gamebloke_libretro.c`,
  `adapters/libretro/gamebloke_libretro.info`, `contracts/hle-services.json`,
  `contracts/hle-evidence.json`, `profiles/agb.json`, `profiles/agb-hle.json`,
  `cmake/CheckHleServices.cmake`, `cmake/CheckProfile.cmake`,
  `scripts/play-playable0-local.sh`, `scripts/run-local-cpu-suites.sh`,
  `scripts/check-installed-consumer.sh`, `tests/gates/jsmolka_case.cmake`,
  `tests/gates/phase41_measure.py`, `tests/gates/phase43_profile.py`.
- Archived Phase 21 record: `git show a72dd49c:.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/{fixture-manifest.json,21-VERIFICATION.md,LIBFUTURO-FIT.md}`
  (not on `main`; manifest SHA-256 `ffddc86...`).
- Phase 48 replay record:
  `.planning/workstreams/bios-less-service-path/milestones/v14.0-phases/48-golden-sun-route-replay-local-private/48-REPLAY.md`.
- libfuturo header and docs at HEAD `3ff0daeef9fb5cb3610649dc8b07a9393e1a8c02`
  (Apache-2.0, experimental; `LF_VIDEO_RGB24`, no GBA profile).
- jsmolka pinned source at `a7113b67e63f83a9b321696ddd7042ccfad6c881` (MIT;
  logo bytes local-only).

### Secondary (MEDIUM confidence)
- GBATEK — GBA Interrupt Control, BIOS Halt Functions, BIOS Memory Copy, BIOS
  Functions, BIOS RAM Usage: <https://problemkaputt.de/gbatek.htm>.
- GBA BIOS Reference — IRQ Dispatcher/Boot/IWRAM, SWI 0x02, 0x04, 0x05, 0x0C:
  <https://retrointernals.github.io/gba-bios-reference/>.
- ARM7TDMI Technical Reference Manual DDI 0210C — exception entry/return:
  <https://documentation-service.arm.com/static/5e8e1323fd977155116a3129>.
- Nintendo AGB Programming Manual v1.1 (third-party-hosted copy; cited, not
  reproduced): <https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf>.
- RetroArch 1.22.2 release, CLI guide, source/man page, and CI Xvfb + xdotool
  workflow: <https://www.retroarch.com/>, <https://docs.libretro.com/guides/cli-intro/>,
  <https://github.com/libretro/RetroArch>.
- Tonc, SWI calls: <https://www.coranac.com/tonc/text/swi.htm>.

### Tertiary (LOW confidence — comparison only, never implementation source)
- mGBA HLE BIOS stub (MPL-2.0), VBA-M (GPL-2.0), emibios (LGPL-3.0) — read only
  as behavioral comparison; no code copied.

---

*Research completed: 2026-12-09*
*Ready for roadmap: yes*
