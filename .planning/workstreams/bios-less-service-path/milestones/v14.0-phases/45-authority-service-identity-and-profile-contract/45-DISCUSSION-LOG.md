# Phase 45: Authority, Service Identity, and Profile Contract - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-08
**Phase:** 45-authority-service-identity-and-profile-contract
**Areas discussed:** G4 authorization (owner gate), closed registry and profile contract, runner and result contract, decision/identity records

---

## G4 authorization (owner gate)

| Option | Description | Selected |
|--------|-------------|----------|
| S1 | Author original, specification-based HLE for the named `cpuset` subset and the `agb-hle` profile; replay the route to the next named stop. | ✓ |
| S2 | Owner BIOS as a local-only runtime oracle through a BIOS-support profile; needs rights confirmation beyond the 2026-11-30 file permission. | |
| S3 | Decline BIOS work; promote the BIOS-free hardware floor instead. | |
| S4 | Record the evidence and stop. | |

**User's choice:** S1 — Author HLE cpuset.
**Notes:** Recorded as the blocking-human G4 decision before any implementation.
Constraints restated: no Nintendo BIOS bytes, no BIOS file, no private content in
public CI.

---

## Closed registry and profile contract

| Option | Description | Selected |
|--------|-------------|----------|
| Separate contract | `contracts/hle-services.json` is the closed authority; the profile's `hle.services` must exactly match its `bios_provider: hle:` names; unknown/duplicate/empty refused with `bad-hle-service`. | ✓ |
| Inline in profile only | The profile is the only registry; membership outside its own list cannot be refused. | |
| Hardcode in validator | Closed set in `CheckProfile.cmake` with no data file. | |

**User's choice:** Separate contract.
**Notes:** Gives Phases 46–47 a machine-readable authority.

| Option | Description | Selected |
|--------|-------------|----------|
| 1 | New profile id and new contract lineage; `agb` v16 untouched. | ✓ |
| 17 | Treat `agb-hle` as `agb` v16's successor. | |

**User's choice:** `profile_version: 1`.
**Notes:** The `agb` v16 profile, pins, and no-BIOS evidence stay unchanged.

---

## Runner and result contract

| Option | Description | Selected |
|--------|-------------|----------|
| `--profile PATH` | Explicit, auditable, relocatable; no flag keeps today's byte-identical behavior. | ✓ |
| Build-time header | CMake generates a header; profile cannot be relocated after install. | |
| Environment variable | Implicit lookup; active profile invisible in the command line. | |

**User's choice:** `--profile PATH`.
**Notes:** Small in-tree reader extracts and validates only `bios_provider`; no
general JSON parser.

| Option | Description | Selected |
|--------|-------------|----------|
| REFUSED + `bad-bios-provider` | Reuses the existing refusal contract; postcondition `guest-not-executed`. | ✓ |
| HARNESS_FAIL | Loses the explicit refusal contract. | |
| REFUSED + `bad-profile` | New code covering the whole profile; splits today's provider failure vocabulary. | |

**User's choice:** REFUSED + `bad-bios-provider`.

---

## Decision and identity records

Decided autonomously as reversible planning choices:

- G4 record: `45-G4-DECISION.md` with 44-G4-OPTIONS-style frontmatter.
- Identity record: separate `45-SWI-0B-IDENTITY.md`, labelled
  `secondary-source-qualified`.
- Profile narrative: `docs/profile-agb-hle.md`, mirroring `docs/profile-agb.md`.
- Result: every grammar-valid provider form passes through verbatim; `machine`
  and `boot` stay fixed.
- Gate: `gate_class: blocking-human` plus `status: authorized`.

## Post-research decisions (2026-12-08)

| Option | Description | Selected |
|--------|-------------|----------|
| `contract_version: 16` | Keep `profile_version: 1`; add the shared policy-contract version the clone implements; four minimum checks read it with a fallback. | ✓ |
| `profile_lineage` | Gate the four minimums by an explicit lineage field. | |
| Revise to 16 | Use `profile_version: 16` and record the deviation. | |

**User's choice:** Add `contract_version: 16`.
**Notes:** `agb` v16 behavior stays unchanged; `profile_version` remains the
lineage's own revision.

| Option | Description | Selected |
|--------|-------------|----------|
| Distinct codes | `profile-missing`, `profile-unreadable`, `bad-bios-provider`, all REFUSED with `guest-not-executed`. | ✓ |
| One code for all | Every profile-load failure uses `bad-bios-provider`. | |

**User's choice:** Distinct codes.

## Claude's Discretion

Internal JSON key names beyond the required registry fields, the reader's
internal structure, and new gate-case names.

## Deferred Ideas

Phase 46 HLE dispatch/execution; Phase 47 synthetic ROM and relocation gate;
Phase 48 Golden Sun replay; v2 BIOS services; BIOS file execution, save,
real-time, presentation, and license/release remain out of scope.
