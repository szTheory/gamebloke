# Drill Dozer Startup Disposition

**Disposition: blocked before launch.** The metadata-only preflight stopped at
`content-permission-missing`. The exact Drill Dozer content permission, its
rights-use record, and an attempt-specific RetroArch host grant are all absent
or invalid in the authorized metadata scope. Phase 24 candidate roles and
Phase 27's generated-diagnostic grant do not authorize this route.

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

## Next action

The owner acts next if the route is to resume: provide exact local content
permission with its source and allowed-use basis, an attempt-specific grant
for the selected RetroArch host, and a host where operating-system-enforced
save denial can be demonstrated. Only then can a separate explicit decision
authorize one bounded attempt. Until those conditions are met, Phase 28's
commercial route remains blocked; the replay and checkpoint phases have no
confirmed machine boundary to act on.
