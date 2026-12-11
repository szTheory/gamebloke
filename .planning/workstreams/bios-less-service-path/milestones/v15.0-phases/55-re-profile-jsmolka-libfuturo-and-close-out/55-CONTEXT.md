# Phase 55: Re-profile, jsmolka, libfuturo, and Close-out - Context

**Gathered:** 2026-12-10
**Status:** Ready for planning

<domain>
## Phase Boundary

Three local-only lanes report honest, source-bound results without blocking the
critical path: a characterization-only post-fix re-profile, a jsmolka pass-count
lane, and a thin libfuturo adapter prototype. The milestone closes with an exact
evidence ceiling: documentation keeps the `agb` v16 evidence and claims nothing
beyond it. No new emulator runtime behavior, no CI gate for the local lanes, and
no tag, release, publication, or extension-request filing.

</domain>

<decisions>
## Implementation Decisions

### Re-profile
- Reuse the existing phase41/43 harnesses and `sample(1)`; bind the measured rate to the exact fixture, build, profile, and guest-work counters, and report it against 59.737 Hz.
- Report characterization-only: no speed threshold, no pass/fail, and no delta across different workloads.

### jsmolka
- Use `scripts/run-local-cpu-suites.sh`, `scripts/derive-local-jsmolka.py`, and `tests/gates/jsmolka_case.cmake`; report pass counts derived from a source-bound table ("passed before a named profile stop"), not a full-suite pass.
- Keep the lane local-only; it is not a CI gate and makes no compatibility claim.

### libfuturo
- Restore the Phase 21 archive directory from `gsd/v4.0-audio` (commit `a72dd49c`) and validate the prototype against its archived literals.
- Implement only a thin BGR555LE to RGB24 prototype (stride 720, extent 115,200, the same `expand5` as the Libretro adapter). No link, vendored header, GBA profile, or extension-request filing.

### Close-out
- State the exact evidence ceiling: keep the `agb` v16 evidence and claim no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation.
- Record the open owner gates (real-time target, libfuturo extension-request filing, license/publication) and the deferred HLE-25 owner session. Make no tag, release, or publication.
- Record the Phase 54 replay record's commercial-title filename as an explicit open policy question; no ROM bytes, digest, or private path is committed.

### Decided autonomously
- [Re-profile] Q: "Which harnesses?" → Selected: "Reuse phase41/43 harnesses and `sample(1)`; bind the rate to the exact fixture/build/profile/counters" — cheap to undo: local characterization only.
- [Re-profile] Q: "Threshold?" → Selected: "No speed threshold; report the measured rate against 59.737 Hz" — cheap to undo: characterization-only by owner decision.
- [jsmolka] Q: "Pass-count basis?" → Selected: "Source-bound table, 'passed before a named profile stop'; not a full-suite pass" — cheap to undo: local-only lane.
- [jsmolka] Q: "CI gate?" → Selected: "No — local lane only" — cheap to undo: not a CI gate by requirement.
- [libfuturo] Q: "Literal source?" → Selected: "Restore the Phase 21 archive from `gsd/v4.0-audio` and validate against its literals" — cheap to undo: archive restoration is reversible.
- [libfuturo] Q: "Integration depth?" → Selected: "Thin BGR555LE to RGB24 prototype; no link, vendored header, GBA profile, or filing" — cheap to undo: prototype only.
- [Close-out] Q: "Claims?" → Selected: "Exact evidence ceiling; keep `agb` v16 evidence; no tag/release/publication" — cheap to undo: docs-only.

### Claude's Discretion
- Exact lane report filenames, the jsmolka table format, the libfuturo prototype file name, and close-out wording, following existing conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/gates/phase41_measure.py`, `tests/gates/phase43_profile.py`, `tests/gates/phase35_benchmark.py`: existing measurement/profile harnesses.
- `scripts/run-local-cpu-suites.sh`, `scripts/derive-local-jsmolka.py`, `tests/gates/jsmolka_case.cmake`: existing local jsmolka lane.
- `gsd/v4.0-audio` at `.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/` (including `LIBFUTURO-FIT.md`): Phase 21 archive and literals.
- `docs/evidence-contract.md`, `docs/v14.0-evidence-ceiling.md`, `docs/verification.md`, `docs/verify.md`: evidence and ceiling conventions.
- `tests/gates/phase48_replay.py` and `phase54_replay.py`: hermetic record-gate pattern for any new lane record.

### Established Patterns
- Local-only lanes are characterization-only, bound to one build/host, and never a CI gate.
- Records separate observation from claim; no overclaim regexes and exact ceiling sentences.
- One canonical local lane: `cmake --workflow --preset ci` for machine checks; local lanes run separately.

### Integration Points
- Phase 55 docs feed the milestone audit and the v15.0 evidence ceiling.
- The Phase 21 archive restoration is a concrete prerequisite for the libfuturo lane.
- The phase 54 replay/owner records are referenced by the close-out, not modified.

</code_context>

<specifics>
## Specific Ideas

- `.planning/research/v15.0-first-visible-session/SUMMARY.md` is authoritative for the phase 55 lane definitions (re-profile, jsmolka counts, libfuturo prototype, evidence ceiling).
- `AGENTS.md` sets the rights, local-content, and no-claim boundaries.
- The Phase 21 archive's `LIBFUTURO-FIT.md` is the literal source for the BGR555LE to RGB24 validation.

</specifics>

<deferred>
## Deferred Ideas

- A real-time target and regression bar (owner gate).
- Filing libfuturo extension requests (owner gate; external publication).
- Any tag, release, or publication (owner gate; no root LICENSE).
- Resolving the Phase 54 replay filename policy (recorded open question).

</deferred>
