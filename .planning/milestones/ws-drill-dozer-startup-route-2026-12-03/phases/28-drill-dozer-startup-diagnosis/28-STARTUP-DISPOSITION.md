# Drill Dozer Startup Disposition

## Current status (2026-12-03)

The owner’s 2026-12-02 project instructions now authorize a bounded, local
RetroArch boot smoke test for directly stored regular `.gba` files in the
approved gameplay-test folder, using BIOS-none and no save-file access. This
supersedes the earlier missing-content-permission reason for that exact scope.
No content bytes were inspected and no game attempt was made for this update.

**The route remains blocked before launch because host-enforced save denial is
unproven.** The macOS default-deny policy probe returned `Operation not
permitted`; its read/write denial controls did not run. The existing gated
route tool also intentionally has no protected-content read or game-process
spawn path, so its synthetic readiness result cannot launch Drill Dozer.
Preserve the no-launch stop until a selected host can prove it prevents save
access before launch. If that gate is established, the owner’s existing
bounded smoke-test authorization applies to the in-scope `.gba` file under the
BIOS-none/no-save constraints.

The sections below preserve the original 2026-12-01 metadata-only disposition
and observations as historical evidence; the old content-permission reason is
not the current blocker.

## Historical disposition (2026-12-01)

The metadata-only preflight stopped at `content-permission-missing`. At that
time, the exact Drill Dozer content permission, its rights-use record, and an
attempt-specific RetroArch host grant were absent or invalid in the authorized
metadata scope. Phase 24 candidate roles and Phase 27's generated-diagnostic
grant did not authorize this route.

The ignored local refusal receipt was independently validated. It records a
metadata-only refusal using an unbound placeholder request; it contains no
verified Drill Dozer content identity and is not a commercial attempt. The
first blocker is an authority boundary, not an observed startup failure.

## Startup observations

| Layer | Status | Reason |
|---|---|---|
| Loader admission or refusal | Missing | Preflight stopped before candidate metadata or loader access. |
| Guest progress and stop reason | Missing | No route process ran, so there are no guest cycles or stop reason. |
| Complete frame validity | Missing | No game execution produced a frame to inspect. |
| Libretro callback delivery | Missing | Drill Dozer was not loaded; generated-fixture callback evidence does not describe this route. |
| RetroArch presentation | Missing | RetroArch was not launched for this route. |
| Input response | Missing | No route input was issued and no application response was observed. |

Each layer is recorded as missing because the preflight returned
`content-permission-missing`. None is inferred from the earlier generated
diagnostic or synthetic checks.

## Profile and host boundary

The intended baseline remains `agb` v16 direct-start, BIOS mode `none`, and
ROM-only. The refusal request does not bind a real attempt to that profile.
No BIOS path was inspected or accessed, and no BIOS provider or profile work is
authorized by this disposition.

The request declared save access denied and not requested. The refusal path
performed no save-file operation; this does not establish operating-system
save denial for a live host. The default-deny macOS sandbox policy could not be
applied (`Operation not permitted`), so its write/read denial controls did not
run. Effective RetroArch configuration, the current installed core binding,
video driver, input mapping, presentation, and application response remain
unobserved.

No commercial game bytes, BIOS, save file, or RetroArch process were accessed
for this disposition.

## Historical next action

The owner acts next if the route is to resume: provide exact local content
permission with its source and allowed-use basis, an attempt-specific grant
for the selected RetroArch host, and a host where operating-system-enforced
save denial can be demonstrated. Only then can a separate explicit decision
authorize one bounded attempt. Until those conditions are met, Phase 28's
commercial route remains blocked; the replay and checkpoint phases have no
confirmed machine boundary to act on.
