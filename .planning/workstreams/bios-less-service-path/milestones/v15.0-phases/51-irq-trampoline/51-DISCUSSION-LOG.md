# Phase 51: IRQ Trampoline - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-10
**Phase:** 51-irq-trampoline
**Areas discussed:** Entry contract, Must-nots, Return contract, Boot state and SP_irq

---

## Entry contract

| Option | Description | Selected |
|--------|-------------|----------|
| Asynchronous HLE unit with a return sentinel | Reuses exception planning, pushes the BIOS frame, calls the handler, returns through a sentinel | ✓ |
| Synthetic BIOS code page | Would require a second execution path and BIOS bytes | |
| Do not implement; stop at no-bios-irq | Leaves the route blocked | |

**User's choice:** Prior approved research decision (SUMMARY.md, "Recommended trampoline contract").
**Notes:** Save exactly `{r0-r3,r12,lr}`; do not save `r4-r11`. Charge entry cost once.

---

## Must-nots

| Option | Description | Selected |
|--------|-------------|----------|
| Guest handler owns IF ack and the flag word | Matches the BIOS dispatcher and two-source agreement | ✓ |
| Trampoline acks IF and writes 0x03007FF8 | Contradicted by the quoted dispatcher listing and the repository | |

**User's choice:** Prior approved research decision (resolved in favor of FEATURES/PITFALLS).
**Notes:** No `IF` write, no `0x03007FF8` write, no `IME`/`IE` change, no default handler.

---

## Return contract

| Option | Description | Selected |
|--------|-------------|----------|
| Sentinel interception, accept sentinel and sentinel-4 | Covers all four documented return forms | ✓ |
| Only intercept exact sentinel | Misses `SUBS PC, LR, #4` style returns | |

**User's choice:** Prior approved research decision.
**Notes:** Pop frame, restore CPSR/SPSR, resume at `popped LR - 4`; refuse nested entry with a named stop.

---

## Boot state and SP_irq

| Option | Description | Selected |
|--------|-------------|----------|
| Keep the frame push; rely on Phase 50 boot state | Fails into a named stop if the stack is zero | ✓ |
| Skip the push to avoid a zero stack | Changes the BIOS contract | |

**User's choice:** Prior approved research decision.
**Notes:** `SP_irq=0x03007FA0` comes from the `agb-hle` v2 boot state.

---

## Claude's Discretion

- Exact sentinel address, refusal-code names, and internal unit kind name.

## Deferred Ideas

- Nested IRQ support with a bounded trampoline stack; SVC/System-mode modeling.

## Decided autonomously

[auto] [Tests] — Q: "Which return forms to test?" → Selected: "all four documented forms plus the sentinel-4 variant" (reversible technical — test-only)
[auto] [Sentinel] — Q: "Where does the sentinel live?" → Selected: "a readable word-aligned reserved address, recorded in the phase record" (reversible technical — internal constant)
[auto] [Pointer guard] — Q: "How are pointer classes tested?" → Selected: "table-driven unit cases for zero/BIOS/I-O/unaligned/unmapped plus ROM/IWRAM positives" (reversible technical — test-only)
