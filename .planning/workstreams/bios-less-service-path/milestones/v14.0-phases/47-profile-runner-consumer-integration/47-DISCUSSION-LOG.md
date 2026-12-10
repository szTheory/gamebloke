# Phase 47: Profile/Runner/Consumer Integration - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-09
**Phase:** 47-profile-runner-consumer-integration
**Areas discussed:** Evidence manifest, profile installation, ROM/checks/lanes

---

## Evidence manifest

| Option | Description | Selected |
|--------|-------------|----------|
| New `hle-evidence.json` | Tracked check-ID authority; a gate compares it to the CI inventory. | ✓ |
| Extend `hle-services.json` | Mixes service semantics with CI bookkeeping. | |
| Reuse `evidence.json` | Wrong layer (fixture/provenance vocabulary). | |

**User's choice:** New `contracts/hle-evidence.json`.

---

## Profile installation

| Option | Description | Selected |
|--------|-------------|----------|
| Install with package | `share/gamebloke/profiles/agb-hle.json`; relocation gate runs the installed profile. | ✓ |
| Copy in the gate | Proves file relocation but not that the package ships it. | |

**User's choice:** Install with package.

---

## Decided autonomously

- [ROM] Generated `owned-hle-cpuset.gba`, digest recorded.
- [Checks] Dispatch + CpuSet memory effects + mailbox verdict, with no-HLE and
  unsupported controls.
- [Lanes] ci + hygiene (hygiene for the manifest/inventory comparison), exact
  inventory rows.

## Claude's Discretion

ROM instruction layout, mailbox case IDs, gate names, and exact JSON keys beyond
the required check-id list.

## Deferred Ideas

Golden Sun replay (Phase 48), close-out (Phase 49), other BIOS services (v2), and
out-of-scope owner gates.
