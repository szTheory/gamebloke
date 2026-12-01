---
phase: "27"
slug: "permitted-host-retroarch-first-launch"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-01"
---

# Phase 27 — Validation Strategy

> Validation contract for the permitted-host RetroArch first launch.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | No product-code test framework applies; this phase records an actual RetroArch UI observation. |
| **Config file** | The prepared task-local `retroarch.cfg`, bound in [27-LAUNCH-RECEIPT.md](27-LAUNCH-RECEIPT.md). |
| **Quick run command** | None. Do not relaunch RetroArch to repeat the completed human observation. |
| **Full suite command** | `cmake --workflow --preset ci` remains the canonical project check; Phase 27 changed no product code and did not rerun hosted CI. |
| **Measured runtime** | Not applicable; no phase-specific test suite ran. |

## Sampling Rate

- No product behavior was changed in Phase 27, so no recurring test was added.
- Check the launch receipt and evidence links when editing the Phase 27 record.
- Keep live application discovery and visible presentation as a human-owned host observation; a synthetic test cannot establish what the installed RetroArch app displays.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------------|-----------|-------------------|-------------|--------|
| 27-01-01 | 01 | 1 | APP-01 | Bind the direct launch to the installed module/info pair, isolated config, and manifest-selected local diagnostic | Read-only artifact audit | One-time checks recorded in 27-LAUNCH-RECEIPT.md: info byte comparison, config path checks, manifest digest comparison, and artifact SHA-256 measurements | Owner observation and launch receipt | green |
| 27-01-02 | 01 | 1 | APP-01 | Distinguish actual RetroArch core identification and guest presentation from prior consumer evidence | Human UI observation | None; owner performed the single prepared launch and observed the live output; read-only CUA inspection captured title/marker | Owner screenshot/report and 27-LAUNCH-RECEIPT.md | green |

## Wave 0 Requirements

- No code or tests were added in this phase.
- Reuse Phase 25's installed-consumer verification and Phase 26's preflight/canonical-local-workflow results only for their documented boundaries; neither substitutes for the Phase 27 UI observation.
- Read-only artifact checks bind the human report to the exact local install. They are recorded as one-time evidence, not as a recurring test suite.

## Manual-Only Verifications

The owner identified a permitted macOS arm64 host and launched the manifest-selected diagnostic in RetroArch 1.22.2. The screenshot shows the green marker; the owner reports that holding Right Arrow moves it and releasing returns it. Read-only inspection of the already-running app window observed the marker and title `RetroArch Gamebloke 0.0.0`, matching the configured Gamebloke name. This completes the permitted-host observation for the isolated direct-load route.

The audible low-pitched tone and approximate 120 BPM rate are qualitative owner observations only. They do not establish host-audio timing, fidelity, or correctness.

## Audit Evidence

- Host: macOS 26.6.2, build 25G83, arm64; RetroArch 1.22.2, bundle version 1.
- The installed `.info` file is byte-equal to `adapters/libretro/gamebloke_libretro.info`; the isolated config points to the installed core and info directories.
- The generated diagnostic's measured SHA-256 matches the `libretro-audio-diagnostic` manifest row. The module, info, config, and diagnostic measurements are recorded in the launch receipt.
- The verifier recorded both Phase 27 roadmap criteria as passed for the isolated direct-load route.
- No RetroArch relaunch, product test, source change, or hosted CI run occurred during validation.

## Validation Sign-Off

- [x] Both plan tasks have a verification path.
- [x] Human-only application presentation is explicitly recorded and not replaced by synthetic evidence.
- [x] Artifact identity checks are bound to the launch receipt.
- [x] No unsupported audio, commercial-game, hardware-accuracy, or menu-enumeration claim is made.
- [x] `nyquist_compliant: true` set in frontmatter: Phase 27 changed no product code; the sole dynamic app behavior requires the completed owner observation.

**Validation:** complete for the isolated direct-load route.
