# Changelog

All notable changes to Gamebloke are recorded here. The file is maintained by
release-please from Conventional Commit titles on `main`; merging the release
pull request is the milestone-boundary release decision.

## [0.3.0-alpha.9](https://github.com/szTheory/gamebloke/compare/v0.3.0-alpha.8...v0.3.0-alpha.9) (2026-12-29)


### Features

* **73:** workload fidelity and exact window verdict ([#74](https://github.com/szTheory/gamebloke/issues/74)) ([b795be1](https://github.com/szTheory/gamebloke/commit/b795be13844bcb4fdd7c44a677d74e7b1c4e2d01))
* **74:** evidence integrity and host validity ([#76](https://github.com/szTheory/gamebloke/issues/76)) ([2900821](https://github.com/szTheory/gamebloke/commit/29008219518c551e49376b7f2429233687a980ed))
* **75:** re-profile, build-configuration A/B, and the Deck handoff ([#77](https://github.com/szTheory/gamebloke/issues/77)) ([59c7f87](https://github.com/szTheory/gamebloke/commit/59c7f8787c8f8a5a62afd9a7c67e776ad71694b4))


### Bug Fixes

* **75:** make the standalone Deck kit load and validate its receipt ([#80](https://github.com/szTheory/gamebloke/issues/80)) ([10f2789](https://github.com/szTheory/gamebloke/commit/10f27893d1c20709093b43a40586725a952f89ad))
* **75:** name a sub-1.0 lever as a regression in the gate ([#78](https://github.com/szTheory/gamebloke/issues/78)) ([445f26a](https://github.com/szTheory/gamebloke/commit/445f26ad8a8a795e3cd799aa20d25ea8f93e0bbd))
* **gates:** read archived requirements after a milestone closes ([#81](https://github.com/szTheory/gamebloke/issues/81)) ([edbface](https://github.com/szTheory/gamebloke/commit/edbface1e3c57dad6f14fd330a4881f893417a43))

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
