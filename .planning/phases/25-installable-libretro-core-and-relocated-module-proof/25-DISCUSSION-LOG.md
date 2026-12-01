# Phase 25: Installable Libretro Core and Relocated Module Proof - Discussion Log

> **Audit trail only.** Decisions are captured in CONTEXT.md; this log records
> the autonomous choices and why they are reversible.

**Date:** 2026-11-30
**Phase:** 25-installable-libretro-core-and-relocated-module-proof
**Areas discussed:** install contract, package verification, installed consumer proof

## Decided autonomously

| Area | Question | Decision | Why it is cheap to undo |
|------|----------|----------|-------------------------|
| Install contract | What opt-in component and relative destinations identify the paired artifacts? | `GameblokeLibretro`; `lib/libretro` module and `share/libretro/info` metadata, same basename | This is a local unpublished install contract with no release consumers. |
| Package verification | How should platform layout and metadata refusal be checked? | Install and relocate on both existing CI platforms; test missing and misnamed metadata | The checker and its task-owned scratch directory can be changed without changing the core. |
| Installed consumer proof | Which guest and frontend seam should exercise the relocated module? | Existing local-only generated diagnostic and dynamic consumer audio mode | The rights-bounded fixture and test are already maintained locally and can be swapped without a public contract change. |

## the agent's Discretion

- Keep package-only checks free of local ROM or BIOS bytes.
- Reuse existing CMake/test inventory and fixture provenance conventions.

## Deferred Ideas

- Isolated RetroArch setup and guide: Phase 26.
- Actual RetroArch discovery and visible launch: Phase 27 blocking-human gate.
- Persistent playlists, Windows packages, commercial compatibility, BIOS support,
  saves, and publication remain outside v8.0.
