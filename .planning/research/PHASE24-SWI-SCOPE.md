# Phase 24 SWI Scope

**Question:** What exact SWI service stops the approved primary route under the current BIOS-none profile, and what evidence is needed to scope the next step?

**Conclusion:** A fresh, bounded exception-trace replay identifies Thumb SWI `0x0B` as the first observed stop. A separately authorized one-purpose replay captured pre-entry R0-R2. Under the still-secondary `CpuSet` interpretation, those values describe a candidate 224-unit, 32-bit transfer (896 bytes) from ROM address space to IWRAM (CPU internal working RAM). No memory contents were read. The numeric SWI is high-confidence; the service name and transfer interpretation are not verified from a primary AGB call reference.

## Findings

- The tracked [Phase 24 Plan 02 summary](../phases/24-bounded-retail-triage/24-02-SUMMARY.md) and the tracked baseline procedure do not include the route's SWI opcode. The documented procedure permits a fresh trace replay with exception mask `4` when machine evidence is needed ([retail-triage.md](../../docs/retail-triage.md)).
- A fresh capture replay was admitted against the current Release runner, the `agb` direct-start/no-BIOS, ROM-only profile, and a neutral input at guest cycle zero. It used the declared 120-frame bound (33,707,520 cycles) and exception tracing only. The guest stopped with `GUEST_STOP / no-bios-swi` after 249,275 guest cycles and 479 instructions. The trace was complete with one exception record, which decodes to Thumb SWI `0x0B`. The raw PC/opcode, receipt, input, and content digest remain in ignored local storage.
- Gamebloke's [CPU trace contract](../../include/gamebloke/gamebloke.h) records the exception instruction address, opcode, and exception kind; its [profile documentation](../../docs/profile-agb.md) says the Thumb SWI immediate is retained. The canonical result JSON still has no CPU register snapshot. A private, opt-in runner trace now attaches pre-entry R0-R2 only to the matching Thumb SWI `0x0B` record.
- ARM's official [ARM7TDMI Technical Reference Manual](https://documentation-service.arm.com/static/5e8e1323fd977155116a3129) says the SWI handler reads the opcode to extract the function number. ARM's [Thumb SVC reference](https://support.arm.com/documentation/dui0489/e/arm-and-thumb-instructions/miscellaneous-instructions/svc) documents the 8-bit Thumb immediate. These sources support decoding the observed Thumb immediate, not the service's GBA-specific name.
- Nintendo's *AGB Programming Manual*, §17, says call arguments are placed in R0-R3 and refers to a separate *AGB System Call Reference Manual* for per-call details. The accessible copy is a third-party mirror, not an official-hosted source ([manual mirror](https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf)). A targeted search did not locate the separate call reference.
- A new authorized, one-purpose replay used a fresh state and the same approved primary route with exception tracing only. The trace captured pre-exception R0-R2 for the matching Thumb SWI `0x0B`. Under the secondary `CpuSet` interpretation, R2 decodes as 224 incrementing 32-bit units, yielding candidate 896-byte source and destination extents. The captured source lies in the ROM address space and the destination in IWRAM. Nintendo's AGB Programming Manual §3.2 identifies the 0x03000000 region as CPU Internal Working RAM ([manual mirror](https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf)). Exact register values and addresses remain in the ignored private trace and receipt. No guest-memory reads or video/audio captures were made.
- The replay reproduced `GUEST_STOP / no-bios-swi` after 249,275 guest cycles and 479 instructions, with one complete matching exception record. The local `verify --case primary` result remains `EVIDENCE_INCOMPLETE`; the Phase 24 route handoff is still non-ready.
- A public SDK inventory reports that a 35-page AGB System Call Reference PDF and HTML directory exist, but it does not provide a working document target. This is a secondary search lead, not primary call evidence ([SDK inventory](https://www.retroreversing.com/game-boy-advance-sdk)).
- **Secondary-source lead:** mGBA's current source labels SWI `0x0B` `GBA_SWI_CPU_SET` ([mGBA enum](https://github.com/mgba-emu/mgba/blob/master/include/mgba/internal/gba/bios.h#L354-L382)); GBATEK describes it as `CpuSet` and lists R0/R1/R2 as source/destination/control inputs ([GBATEK SWI 0Bh](https://mgba-emu.github.io/gbatek/#bios-memory-copy)). These are useful independent cross-checks, but they do not replace Nintendo's per-call reference or establish the arguments in this run. The `CPUSet` name remains a high-confidence working hypothesis, not a primary-source-qualified fact.

## Inference

The raw Thumb encoding identifies the numeric service as `0x0B`; this is a per-run observation, not a title-wide requirement. mGBA and GBATEK independently map that number to `CpuSet`, so that remains the likely service. The captured registers are observations, while their role as source, destination, and control values is inferred from those secondary references. The candidate 896-byte spans are therefore conditional address arithmetic, not proof of actual accesses. The BIOS-none policy stops before vector execution, so the result does not show the service's behavior or whether the title can proceed under another authorized provider.

## Remaining Evidence and Scope

1. Locate a primary AGB call reference for the meaning and calling convention of service `0x0B`. The Nintendo Programming Manual confirms the general R0-R3 argument convention but points to that separate reference for per-call detail. Until it is found, keep `CpuSet` labeled as a likely interpretation and the durable machine claim at the numeric SWI level.
2. The owner separately authorized one-purpose R0-R2 and candidate-extent instrumentation; that capture is complete and kept private. It does not authorize a BIOS handler/provider, BIOS bytes, profile change, or another title probe.
3. Only after a separately authorized response to this first call can a fresh replay establish the next guest checkpoint or blocker. Do not infer video, save-device, timing, or performance work from this stop.

The trace-only replay is an evidence result, not Phase 24 closure. Running `verify --case primary` against its one-purpose private manifest returned `EVIDENCE_INCOMPLETE`, because the manifest does not contain the full route disposition/handoff. The established Phase 24 handoff remains non-ready.

## Unknowns

- The primary-source service name and full semantics for SWI `0x0B` (likely `CpuSet`).
- The primary-source meaning of R0-R2 for SWI `0x0B`; the captured values are private and their `CpuSet` roles remain an inference.
- Whether the candidate address spans correspond to the actual operation of a Nintendo SWI handler; no handler ran and no guest memory was read.
- The next guest checkpoint after an authorized handler/provider, and any later profile or device needs.

## Bounded Primary-Source Search Update (2026-11-28)

### Source observations

- The Nintendo-authored *AGB Programming Manual*, §17 (printed pp. 165–166), directs readers to the separate *AGB System Call Reference Manual* for call-specific detail. Its general call description places arguments in R0–R3 before `SWI<Number>`; it does not identify SWI `0x0B` or document that service's parameter meanings. The accessible copy is still a third-party mirror, not Nintendo-hosted documentation: [AGB Programming Manual PDF](https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf).
- A public SDK inventory names the missing reference as “AGB System Call Reference.PDF” and gives an HTML location, `/AllManual/syscall`, but the inventory does not provide a working target to the manual itself: [Game Boy Advance SDK inventory](https://www.retroreversing.com/game-boy-advance-sdk).

### Search observations

- Searched the exact manual title and filename, the title with `0Bh`, `filetype:pdf`, `site:archive.org`, and the indexed `/AllManual/syscall` location. Results exposed third-party SDK inventory pages and mirrors of the general AGB Programming Manual, but no accessible Nintendo-authored per-call reference or other primary description of SWI `0x0B`.
- This is a bounded search result, not proof that the reference is unavailable elsewhere.

### Measured project observations

- No new project replay, ROM inspection, BIOS inspection, register capture, memory read, or guest measurement was performed for this search. The measured observations above are unchanged.

### Inference

- Nintendo's manual independently supports only the generic register-passing convention. The `CpuSet` service name, R0/R1/R2 roles, and transfer semantics remain based on secondary material plus the previously recorded run-specific register capture. The existing likely interpretation is still unqualified by a primary per-call source.

### Recommendation and scope

- Keep the established route handoff non-ready and keep the current Phase 24 scope gate: no BIOS handler/provider, BIOS bytes, profile change, or further title probe follows from this documentation search.
- If the original reference becomes available through a rights-reviewed source, use it to resolve the SWI name, per-register calling convention, and semantics before making those durable machine claims.

### Remaining unknowns

- Whether the separately referenced Nintendo AGB System Call Reference can be obtained from another accessible, rights-reviewed source.
- The primary-source service name and per-register semantics for SWI `0x0B`; current inference remains secondary-source-qualified only.

## Narrow Primary-Source Recheck (2026-11-29)

- **Sources checked and verdict:** Nintendo's AGB Programming Manual §17 (accessible copy hosted by a third party) establishes only generic argument placement in R0–R3 and points to the separate *AGB System Call Reference Manual* ([§17, pp. 165–167](https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf)). ARM's official Thumb SVC reference describes the instruction immediate, not Nintendo's per-call service ([ARM SVC reference](https://support.arm.com/documentation/dui0489/e/arm-and-thumb-instructions/miscellaneous-instructions/svc)). This bounded search did not locate an accessible first-party per-call entry for `0x0B` `[VERIFIED: this session's bounded web-search output]`; the sources in hand do not establish the service name, R0/R1/R2 meanings, R2 control bits, or transfer behavior.
- **Remaining route gate:** The verified Phase 24 result remains `OWNER_DECISION, reason scope-decision-open` [VERIFIED: `.planning/phases/24-bounded-retail-triage/24-VERIFICATION.md:95-99`]. Before downstream route selection, the exact call interpretation needs a primary basis if it is used to scope a response; any provider/profile change needs separate authorization; and a fresh, bound replay under the approved path must establish a next guest checkpoint or blocker. The alternate still has no supported endpoint. Phase 25 is explicitly gated on Phase 24 selecting a viable route: “after Phase 24 has selected a viable route” [VERIFIED: `.planning/ROADMAP.md:84-97`]. No replay, content inspection, handler, profile change, or route selection was performed in this recheck.
