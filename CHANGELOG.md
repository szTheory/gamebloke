# Changelog

All notable changes to Gamebloke are recorded here. The file is maintained by
release-please from Conventional Commit titles on `main`; merging the release
pull request is the milestone-boundary release decision.

## [0.3.0-alpha.8](https://github.com/szTheory/gamebloke/releases/tag/v0.3.0-alpha.8) (2026-12-20)

### Features

- Libretro telemetry every 300 guest frames with a three-state audio-buffer-status contract and a scripted Start/A/Right schedule
- An x86_64 profile producer and a hosted profile recorded as `no-dominant-cost`
- Direct CPU units quote each access once per run, with a stale-quote control proving nothing is re-quoted
- A deterministic 20-frame instruction ceiling (638,078) with a seeded refusal control
- A self-validating Deck qualification kit with a headless receipt path and one recorded Deck session

### Bug Fixes

- The run loop no longer zeroes `time_operations` or `trace_records` each iteration, with a seeded per-unit difference caught by the differential
- The release preflight refuses bad tags, version mismatches, existing releases, and unvalidated commits; the publish step attests and re-verifies the assets
