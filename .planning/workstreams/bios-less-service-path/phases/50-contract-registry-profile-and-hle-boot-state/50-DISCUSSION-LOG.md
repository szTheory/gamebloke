# Phase 50: Contract, Registry, Profile, and HLE Boot State - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-09
**Phase:** 50-contract-registry-profile-and-hle-boot-state
**Areas discussed:** Registry schema and service set, Runner provider list and mask, Profile v2 and boot state

---

## Registry schema and service set

| Option | Description | Selected |
|--------|-------------|----------|
| Per-service `kind` in the existing array (schema /2) | Keeps one registry; the IRQ trampoline is a first-class non-SWI service | ✓ |
| Separate `hle.irq` capability outside `services` | Splits the registry into two authorities | |
| Fake SWI number for the IRQ trampoline | Avoids a schema change but invents a contract | |

**User's choice:** Prior approved research decision (SUMMARY.md, "Contract integration needs a deliberate schema decision").
**Notes:** The closed set is `cpuset`, `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, `irq`. Unknown/empty/duplicate/misspelled names refuse at profile time.

---

## Runner provider list and mask

| Option | Description | Selected |
|--------|-------------|----------|
| Bounded comma-list parser | Supports the new services without a per-name special case | ✓ |
| Keep exact `hle:cpuset` compare and add per-service branches | Repetitive; grows with each service | |

**User's choice:** Prior approved research decision.
**Notes:** Mask 0 stays byte-identical; unknown/malformed tokens refuse the run.

---

## Profile v2 and boot state

| Option | Description | Selected |
|--------|-------------|----------|
| Profile v2 + explicit project-selected boot state | `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, `0x03007FFC=0` | ✓ |
| No boot state; rely on the guest to set stacks | The trampoline push would fault at `SP_irq=0` | |
| Bump `agb` v16 instead of `agb-hle` | Invalidates ~17 pins and the preserved v16 evidence | |

**User's choice:** Prior approved research decision (SUMMARY.md, "`SP_irq = 0` under direct-start").
**Notes:** Apply once after reset+load and re-apply after every reset; label project-selected, not BIOS equivalence. `agb` v16 and its pins stay unchanged.

---

## Claude's Discretion

- Exact refusal-code names, the parser's fixed maximum length, and the boot-state JSON shape.

## Deferred Ideas

- `HALTCNT` as a guest-writable register; nested IRQ support; SVC/System-mode modeling.

## Decided autonomously

[auto] [Registry] — Q: "Where does the `kind` field live?" → Selected: "a per-service `kind` field in the existing `services` array, with a schema bump to /2" (reversible technical — decided autonomously: the registry is a local JSON contract with one parity gate)
[auto] [Runner] — Q: "How is the provider list parsed?" → Selected: "a bounded comma-list parser with a fixed maximum length, reusing the existing profile read path" (reversible technical — decided autonomously: internal code)
[auto] [Tests] — Q: "What test approach?" → Selected: "extend the existing CMake contract/parity gates and add unit tests in the existing C test binary; no new dependency" (reversible technical — decided autonomously: test-only)
