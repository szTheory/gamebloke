# Phase 26: Isolated RetroArch Setup and First-Use Guide - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log records autonomous selections.

**Date:** 2026-11-30
**Phase:** 26-Isolated RetroArch Setup and First-Use Guide
**Areas discussed:** Prepared direct launch, writable-path isolation, first-use guide and evidence boundary

---

## Decided autonomously

[auto] [Prepared direct launch] — Q: "What interface should prepare and display the direct-launch command?" → Selected: "A standard-library Python helper accepts the installed prefix, diagnostic, task root, and RetroArch executable, writes the isolated config, prints a shell-quoted command, and never executes it." (reversible technical — decided autonomously: the helper is new and private to this milestone)

[auto] [Prepared direct launch] — Q: "How should the installed module and metadata paths be selected?" → Selected: "Derive the expected module suffix and relative path from the supported host and prefix, reject a mismatched override, and point `libretro_info_path` to the installed metadata directory." (reversible technical — decided autonomously: these local path checks can be adjusted before the guide is relied on)

[auto] [Writable-path isolation] — Q: "How should the config prevent writes to ordinary RetroArch state?" → Selected: "Write a dedicated config and all mutable directories below a fresh task root, disable config save-on-exit and content history, and refuse unsafe or non-empty roots." (reversible technical — decided autonomously: the task-local layout is disposable and does not migrate user data)

[auto] [Writable-path isolation] — Q: "What should the automated negative controls exercise?" → Selected: "Use synthetic stand-ins to reject wrong core/content/extension and escaping or symlinked paths, while checking an external user-config sentinel is unchanged." (reversible technical — decided autonomously: the test seam is content-free and can be extended independently)

[auto] [First-use guide and evidence boundary] — Q: "Where and how should the developer guide be organized?" → Selected: "Add one focused guide under `docs/`, covering install, local diagnostic generation, command preparation, supported platforms, and evidence limits." (reversible technical — decided autonomously: the guide can be moved without changing the accepted workflow)

[auto] [First-use guide and evidence boundary] — Q: "What may Phase 26 claim about launch and audio?" → Selected: "Claim only isolated config/command preflight; describe Phase 24.1's scripted PCM evidence narrowly and keep actual application discovery/presentation in Phase 27." (reversible technical — decided autonomously: the selection preserves the approved phase boundary)

## the agent's Discretion

- Use small CMake/CTest wiring for the content-free preflight and place it in the existing CI inventory.
- Separate read-only installed inputs from writable task-root paths.

## Deferred Ideas

- Actual RetroArch discovery and visible launch on a permitted host remains Phase 27.
- Persistent playlists, library scanning, Windows, commercial content, BIOS support, saves/save states, broader compatibility, and release remain outside Phase 26.
