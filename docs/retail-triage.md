# Local retail triage

This procedure records a bounded local result for the three owner-approved
candidate roles: primary, conditional alternate, and independent scene case.
It does not qualify general compatibility, hardware accuracy, normal-speed
playability, or redistribution rights.

## Private enrollment

Use only the owner-approved local gameplay set. Inspect only regular `.gba`
files directly in its authorized directory, and preflight only the three
approved candidate roles. Do not traverse subdirectories or inspect other file
types. The owner’s local-use grant is a separate permission binding; a matching
digest establishes identity, not permission. Keep the manifest, provenance,
digests, exact paths, per-attempt inputs, captures, traces, and logs in ignored
local storage. Never copy them into source control, shared build logs, public CI,
issues, or release artifacts.

Set `GAMEBLOKE_PHASE24_MANIFEST` in the current shell to the private manifest.
Do not print the value. The CLI refuses execution when `CI` is present.
Enrollment binds the approved source and revision, checked header, exact build,
`agb` profile, bounded input schedule, and local-only permitted use. If any of
those bindings changes, create a separate documented enrollment; preserve the
old record and do not replace a failed binding in place.

## Build and preflight

If the bound Release runner is absent, configure and build only the runner
target:

```sh
cmake --preset phase24-retail
cmake --build build/phase24-retail --target gamebloke-run
```

Run the generated tracer and admission controls against that exact runner before
any candidate launch. Then preflight each approved case by its private case ID:

```sh
python3 scripts/verify-retail-triage-local.py preflight \
  --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case "$CASE_ID"
```

`ADMITTED` means the current metadata and bindings passed preflight. `MISSING`
or `REFUSED` is a preserved per-candidate outcome and does not start the guest.
Preflight does not establish gameplay behavior or compatibility.

## Bounded probes and replays

Start the primary first with its neutral input and declared initial 120-frame
guest bound. The CLI enforces the case’s cycle bound and a separate 90-second
host watchdog. Use a fresh process for every attempt, keep its log private, and
preserve baseline results unchanged. Repeat the exact tuple from fresh state.
Each receipt binds the exact manifest digest and case input. Editing the
manifest invalidates older attempts for route or scene decisions; repeat the
same bounded tuple under the new manifest before relying on its receipts.
Only if that evidence documents a reproducible blocker that collides with the
approved endpoint may the conditional alternate run. Its own admitted attempt
and target evidence are required before it can be selected. Run the independent
scene case after the primary’s first attempt or preflight refusal regardless
of the commercial route disposition.

```sh
python3 scripts/verify-retail-triage-local.py probe \
  --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case "$CASE_ID"
```

Baseline runs use no capture flags. If machine evidence is needed, make a fresh
capture replay with the smallest useful observation, such as
`--trace-mask 4`; use `--capture-video` only when a complete frame can answer a
specific visual question. A capture replay is a separate attempt. If it fails,
preserve that failure alongside the unchanged baseline. Do not infer cause
from a timeout, a host failure, or a matching output digest.

The initial bound limits observation, not effort or suitability. Expand only
when the prior attempt shows useful continuing progress, and record the next
bound and input schedule privately before running it. Do not extend a probe
after a reproducible earlier stop already explains why later input is
unreachable. Bind every replay to its fresh state, complete timed input,
profile, runner, and exact candidate. Keep title-specific checkpoints separate
from generic mailbox status, frames, and byte equality. If the runner cannot
identify a named scene, retain the gap or a pending private frame interpretation;
do not label a scene from a hash or elapsed time.

## Stored evidence checks

Use `verify` to inspect stored receipts only; it does not launch a guest:

```sh
python3 scripts/verify-retail-triage-local.py verify \
  --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case primary
python3 scripts/verify-retail-triage-local.py verify \
  --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case hamtaro
python3 scripts/verify-retail-triage-local.py verify \
  --manifest "$GAMEBLOKE_PHASE24_MANIFEST" --case handoff
```

Interpret the privacy-safe statuses as follows:

| Status | Meaning |
| --- | --- |
| `EVIDENCE_VERIFIED` | Receipt bindings support the recorded route or independent checkpoint/blocker. This alone does not establish broad compatibility. |
| `OWNER_DECISION` | A concrete scope prerequisite is recorded; related expanded work remains stopped. |
| `SCENE_REVIEW_REQUIRED` | A complete, meaningful private frame pair may settle the named scene, so local visual interpretation remains pending. |
| `EVIDENCE_INCOMPLETE` | A lane or title-specific endpoint remains unverified. |
| `REFUSED` / `MISSING` | Preflight did not admit the candidate; no guest result is claimed. |
| `HARNESS_FAIL` | The stored evidence or execution boundary failed validation; do not use it for a route decision. |

`EVIDENCE_VERIFIED` is not a phase-ready result when another lane or scope gate
is unresolved. A concrete BIOS, backup-device, profile, or broader-scope
prerequisite requires a private evidence-backed owner decision before expanding
that work. Keep the decision non-ready until the owner resolves it. Any
conditional visual check should ask only whether the exact private frames show
the named scene and action; it must not duplicate machine verification or ask
for live playability review.

## Generated controls and canonical verification

Run the generated route, scene, and handoff controls serially to avoid their
temporary test workspaces colliding. These controls use generated inputs only.
Then run the canonical local workflow:

```sh
python3 tests/retail_triage_local_test.py \
  --runner build/phase24-retail/gamebloke-run --case route-policy
python3 tests/retail_triage_local_test.py \
  --runner build/phase24-retail/gamebloke-run --case scene-policy
python3 tests/retail_triage_local_test.py \
  --runner build/phase24-retail/gamebloke-run --case handoff-policy
cmake --workflow --preset ci
```

Do not run private candidate probes in CI, launch live RetroArch, or publish
private evidence. Public reporting should contain only the sanitized handoff
state and any required owner action.
