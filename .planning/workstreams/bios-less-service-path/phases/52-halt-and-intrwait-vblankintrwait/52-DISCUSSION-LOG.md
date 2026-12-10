# Phase 52: Halt and IntrWait/VBlankIntrWait - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-10
**Phase:** 52-halt-and-intrwait-vblankintrwait
**Areas discussed:** Halt, IntrWait/VBlankIntrWait, Planner dispatch

---

## Halt (SWI 0x02)

| Option | Description | Selected |
|--------|-------------|----------|
| Reuse the existing HALTED state | Wakes on `(IE & IF) != 0` independent of IME/CPSR.I; preserves IF | ✓ |
| Model HALTCNT as a guest-writable register | Expands scope beyond the named service | |

**User's choice:** Prior approved research decision.
**Notes:** Return immediately when an interrupt is pending; do not clear IF.

---

## IntrWait (SWI 0x04) / VBlankIntrWait (SWI 0x05)

| Option | Description | Selected |
|--------|-------------|----------|
| Flag-word wait with the guest handler running | Preserve CPSR.I, force IME=1, wait on 0x03007FF8 | ✓ |
| Wait on IF & IE or suppress the handler | Skips the game's per-frame IRQ work | |

**User's choice:** Prior approved research decision (SUMMARY.md, "Corollary conflict").
**Notes:** `VBlankIntrWait` is `IntrWait(1,1)`; a `CPSR.I=1` caller ends in a bounded timeout.

---

## Planner dispatch

| Option | Description | Selected |
|--------|-------------|----------|
| Per-service plan/executor dispatch | Each service gets its own planner; cpuset byte-identical | ✓ |
| Extend the hardcoded CpuSet planner with branches | Grows the wrong seam | |

**User's choice:** Prior approved research decision.
**Notes:** Dispatch seam used by every later service.

---

## Claude's Discretion

- Exact refusal-code names, wait-completion helper name, and test selector name.

## Deferred Ideas

- `HALTCNT` as a guest-writable register; nested IRQ support; SVC/System-mode modeling.

## Decided autonomously

[auto] [Tests] — Q: "How is the flag word seeded?" → Selected: "the synthetic handler increments a memory counter and ORs the serviced bit into 0x03007FF8" (reversible technical — test-only)
[auto] [Timeout] — Q: "What bounds a hung wait?" → Selected: "the existing unit/cycle budget, surfaced as a named wait-timeout stop" (reversible technical — internal policy)
[auto] [VBlank] — Q: "Separate service or wrapper?" → Selected: "VBlankIntrWait delegates to IntrWait(1,1)" (reversible technical — internal code)
