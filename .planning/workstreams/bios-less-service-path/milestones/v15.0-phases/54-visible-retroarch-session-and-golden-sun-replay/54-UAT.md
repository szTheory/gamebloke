---
status: testing
phase: 54-visible-retroarch-session-and-golden-sun-replay
source: [54-VERIFICATION.md]
started: 2026-12-10T19:43:11Z
updated: 2026-12-10T19:43:11Z
audit_acknowledged:
  milestone: v15.0
  at: 2026-12-10
  gap_snapshot: "testing::scenarios=1"
---

## Current Test

number: 1
name: Owner-run RetroArch session on a permitted macOS host
expected: |
  On a permitted macOS host with RetroArch 1.22.2, build `build/hle-session`,
  run `scripts/play-hle-session-local.sh --check` then `--smoke`, then launch
  interactively no-input vs A-held. The log contains the content-loaded marker,
  `Gamebloke marker hle-option value=agb-hle mask=0x0000003f boot_state=applied`,
  and at least one `Gamebloke marker frame-observation ... capture_state=2 captured_rows=160 fresh=1`.
  `saves/` and `states/` are empty. The marker visibly changes when A/Right is held.
  Fill `54-OWNER-SESSION.md` and set `status: observed`; keep `presentation_claim: blocking-human`,
  `playability: not-claimed`, `real_time: not-claimed`, and `claims: none`.
awaiting: user response

## Tests

### 1. Owner-run RetroArch session on a permitted macOS host
expected: Fresh 160-row frame and a guest-visible input response observed by the owner; no save/state files; no presentation or playability claim.
result: [pending]

## Summary

total: 1
passed: 0
issues: 0
pending: 1
skipped: 0
blocked: 0

## Gaps
