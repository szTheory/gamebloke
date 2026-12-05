---
phase: 27-permitted-host-retroarch-first-launch
verified: "2026-12-01T15:46:51Z"
status: passed
score: "2/2 roadmap criteria verified for the isolated direct-load route"
covered_files:
  - .planning/phases/27-permitted-host-retroarch-first-launch/27-01-PLAN.md
  - .planning/phases/27-permitted-host-retroarch-first-launch/27-01-SUMMARY.md
  - .planning/phases/27-permitted-host-retroarch-first-launch/27-LAUNCH-RECEIPT.md
  - adapters/libretro/gamebloke_libretro.c
  - adapters/libretro/gamebloke_libretro.info
  - scripts/prepare-retroarch.py
  - tests/fixtures/libretro-audio-manifest.json
covered_digest: "v4:sha256:9f2fdfc29fd02e5c7ec44213a6efd942b6bbff0ec37ee211b85fbe49060700e9"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 3
  total: 3
  not_honored: []
human_verification: []
---

# Phase 27: Permitted-Host RetroArch First Launch Verification

**Phase Goal:** On a permitted host, the owner can confirm that RetroArch
identifies the installed Gamebloke core and visibly opens the generated
diagnostic through the isolated setup.
**Verified:** 2026-12-01T15:46:51Z
**Status:** Passed for the isolated direct-load route.
**Re-verification:** No — no earlier verification gaps were recorded.

## Goal Achievement

### Roadmap Success Criteria

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | In the actual application on the permitted host, the owner can identify the installed Gamebloke core and its matching name metadata through the isolated configuration. | ✓ VERIFIED | The owner identified a permitted macOS arm64 host. RetroArch 1.22.2 was run with the task-local config and explicit installed module path. Read-only inspection of that existing app window observed the title "RetroArch Gamebloke 0.0.0". The installed info file has display_name and corename equal to Gamebloke and byte-matches tracked metadata; the config points to its installed directory. The Libretro adapter independently reports the same core name and version. This verifies the identity on the direct-load route; it does not establish whether the title came from the info file or the Libretro API, nor menu enumeration or info-only fields. |
| 2 | The owner can open the generated .gba diagnostic with the installed core, observe visible output, and bind the observation to host, RetroArch version, and the exact setup. | ✓ VERIFIED | The owner-provided screenshot shows the green marker. The owner reports that holding Right Arrow moves it right and releasing returns it to its start. Read-only inspection of the same running window confirmed the marker and title. The receipt binds the direct launch to macOS 26.6.2 build 25G83 arm64, RetroArch 1.22.2 (bundle version 1), the installed module and metadata pair, isolated config, and manifest-selected diagnostic. |

**Score:** 2/2 roadmap criteria verified for the isolated direct-load route.

## Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| 27-LAUNCH-RECEIPT.md | Owner observation and exact launch artifact binding | ✓ VERIFIED | Records host/app versions, direct -L selection, owner screenshot/report, read-only window title, and measured hashes. The generated diagnostic remains in ignored local build storage. |
| 27-01-PLAN.md and 27-01-SUMMARY.md | Executable scope and completion record | ✓ VERIFIED | Plan covers both roadmap criteria and makes no claim about menu enumeration, info-only fields, or host-audio quality. Summary records the owner-performed observation and its evidence boundary. |
| 27-VERIFICATION.md | Separate verdicts for both roadmap criteria | ✓ VERIFIED | This report distinguishes core identity, visible guest presentation, and prior automated consumer evidence. |

## Artifact and Data-Flow Checks

The installed module is a Mach-O arm64 bundle. The installed info file compared
byte for byte with adapters/libretro/gamebloke_libretro.info. Its SHA-256 is
1d95c340581a7a7f5efdd19e99b2a8a043472d8064193b87bb15b2a5c0bd96ea.

The exact generated diagnostic hash,
24d8ba2497dbf765f179ad1474a1c496e4175ee4d2a43f86225cd92f283dae98, matches
the libretro-audio-diagnostic row in tests/fixtures/libretro-audio-manifest.json.
The fixture is project-authored, requires no BIOS, and is authorized for
local-only use.

| Input | Consumer | Result | Status |
|---|---|---|---|
| Installed module and same-basename info file | Isolated config (libretro_directory, libretro_info_path) and explicit -L launch | RetroArch identified the running core as Gamebloke; the displayed name agrees with the installed metadata name. | ✓ FLOWING |
| Manifest-selected generated .gba diagnostic | RetroArch direct-load command | Owner observed the marker and reported keyboard-responsive movement. | ✓ FLOWING |
| Launch receipt and artifact digests | This verification report | Both roadmap criteria are traced to the owner observation and local artifact measurements. | ✓ FLOWING |

The GSD key-link query did not recognize the receipt-to-manifest data link or
the report's relative Markdown receipt link. Both were checked manually: the
receipt's fixture ID and image digest match the manifest row, and this report
links to the receipt in the same phase directory.

## Behavioral Evidence

| Behavior | Evidence | Result | Status |
|---|---|---|---|
| Actual RetroArch loads the installed Gamebloke module and opens the diagnostic | Owner's direct launch report; existing app window title "RetroArch Gamebloke 0.0.0"; installed module path bound in the receipt | Core identity appeared in the live app. | ✓ PASS |
| The diagnostic presents its marker and responds to keyboard input | Owner screenshot and report: green marker visible; Right Arrow moves it while held; release returns it. Read-only inspection confirmed the same running window and marker. | Visible, responsive output observed. | ✓ PASS |

No app relaunch, code test, or hosted run was performed during verification.
The existing Phase 25 dynamic consumer and Phase 26 preparation checks remain
separate evidence and were not treated as proof of this live application run.

## Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| APP-01 | 27-01-PLAN.md | Confirm actual RetroArch core identity and visible diagnostic on a permitted host through the isolated setup. | ✓ SATISFIED for direct-load route | Owner-performed live launch, app title, input response, host/app versions, and artifact bindings in 27-LAUNCH-RECEIPT.md. |

All three trackable Phase 27 context decisions are honored.

## Test Quality and Anti-Patterns

No code or tests were added by Phase 27. The app behavior required human
observation and was supplied by the owner; no synthetic test is substituted
for that evidence. No plan-declared probe applies. No debt markers or empty
implementations were found in the Phase 27 plan, summary, context, or receipt.

## Human Verification

No Phase 27 human verification remains outstanding. The owner supplied the
screen observation and input response; app version, host version, title, and
artifact bindings were recorded separately.

## Scope Limits

The owner heard a low-pitched repeating tone and estimated its pace at about
120 BPM. This is a subjective host observation only; it does not establish
host-audio timing, fidelity, or correctness. The result does not establish
commercial-game compatibility, hardware accuracy, physical-controller
behavior, RetroArch core-menu enumeration, info-only fields, or the source
of the displayed title. The screenshot remains in the conversation and was
not copied into the repository.

No Phase 27 goal gaps remain for the isolated direct-load route.

---

_Verified: 2026-12-01T15:46:51Z_
_Verifier: the agent (gsd-verifier)_
