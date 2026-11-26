# Phase 24: Bounded Retail Triage - Context

**Gathered:** 2026-11-26
**Status:** Ready for planning

<domain>
## Phase Boundary

Verify the approved local retail candidates before guest execution, run fresh-state
bounded probes to identify the first confirmed prerequisite for the commercial
gameplay route, and independently reproduce Hamtaro: Ham-Ham Heartbreak reaching
the scene after new-game name entry or its first blocker. Select the primary or
approved alternate route from evidence, or record a scope decision before work
that would materially expand the current profile or milestone. This phase does
not qualify live RetroArch gameplay, broaden hardware claims, or authorize a new
BIOS, backup-device, or machine-profile scope.

</domain>

<decisions>
## Implementation Decisions

### Owner-approved route and probe outcomes
- **D-01:** Probe Mario Kart: Super Circuit first under the existing `agb`
  direct-start profile. WarioWare, Inc. is the approved alternate only when a
  documented primary-route blocker makes Mario Kart unsuitable for v7.0. Record
  the selected route, nearest confirmed checkpoint, first unmet prerequisite,
  and evidence for any switch.
- **D-02:** Probe Hamtaro independently from the commercial route. Its target is
  the scene after new-game name entry or a reproducible first blocker within a
  declared bound. Keep the historical mGBA report as the scene-selection
  rationale only; Gamebloke's observed behavior supplies its own result and
  causal claims.
- **D-03:** Distinguish candidate admission/preflight, guest stop, stalled
  progress, timeout, and host failure. A timeout or unexplained stop alone does
  not establish a game prerequisite or justify switching routes. Attribute a
  cause only when the run evidence supports it.

### Local content and evidence boundary
- **D-04:** Use the owner-approved local candidate set only in ignored local
  storage. The private record binds the actual core build, title and revision,
  image digest and source, timed input, machine profile, boot mode,
  backup-device status, and permitted use. Retail images, identifying receipts,
  saves, captures, and private paths stay out of source control, public CI, and
  public logs. A digest establishes byte identity, not rights.
- **D-05:** Run metadata/preflight checks before guest probes and run bounded
  probes before expensive fixes. Keep unknown results explicit; a preflight
  pass proves candidate metadata, not guest behavior, compatibility, or hardware
  accuracy.

### Scope gate
- **D-06:** Continue with Mario Kart when a confirmed gap fits the existing
  profile and v7.0 scope. If evidence shows a specific BIOS or backup-device
  prerequisite, or if both gameplay routes require a new profile or materially
  broader work, record the concrete evidence and stop for an owner scope
  decision before expanding that work. The current approved wording is retained;
  no numeric effort threshold is introduced before probe evidence exists.

### The agent's discretion
- Choose the declared guest-cycle bound, timed input schedule, semantic
  checkpoint representation, private receipt format, and headless probe
  orchestration during research/planning. Keep guest-cycle limits separate
  from host watchdogs, use fresh state for each probe, and make any timeout or
  dependency skip visible.
- Reuse existing C17/CMake and API patterns. Keep the dependency tree flat;
  add no dependency without concrete value. Public automation may use only a
  fixture reviewed for that environment and with explicit permitted use.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope, requirements, and product policy
- `.planning/PROJECT.md` — product goals, profile boundaries, evidence limits,
  and local-content rights policy.
- `.planning/REQUIREMENTS.md` — FIX-02, PLAY-04, and PLAY-05 acceptance
  requirements and their phase mapping.
- `.planning/ROADMAP.md` — Phase 24 success criteria, probe ordering, and the
  conditional BIOS/backup-device and broader-scope review gate.
- `.planning/research/V7.0-MILESTONE-SCOPE.md` — owner-approved v7.0 route,
  current candidate metadata baseline, and rationale for the independent
  Hamtaro scene.
- `docs/evidence-contract.md` — result classifications, provenance, and the
  rule that a matching digest does not grant rights.
- `profiles/agb.json` — current `agb` profile fields and modeled limits.

### Existing runtime and bounded-run behavior
- `.planning/phases/04-cpu-execution-core-and-headless-runner/04-CONTEXT.md`
  — guest-cycle bounds and the separation between emulated time and host time.
- `include/gamebloke/gamebloke_v1.h` — timed input, cycle budget, stop outcome,
  and machine observation fields available to a local probe consumer.
- `src/api_v1.c` — implementation of the public session API and bounded run
  outcomes.
- `docs/verification.md` — prior local Libretro/RetroArch evidence and the
  still-unresolved managed-host launch denial relevant to the later live phase.

### Local verification and private-data patterns
- `scripts/verify-libretro-local.sh` — local-only synthetic-fixture path,
  manifest/digest checks, ignored generated output, and negative controls; this
  does not yet preflight or run the retail candidates.
- `tests/terminal_frontend_test.py` — semantic input, video, lifecycle, and
  refusal checks through the existing diagnostic guest.
- `scripts/verify-phase11-baseline-triage.sh` — ignored evidence receipts bound
  to actual inputs, plus the rule that matching statuses alone do not establish
  a cause.
- `.gitignore` — ignored build, private, and fixture storage boundaries.

### Historical scene-selection source
- [mGBA issue #2131](https://github.com/mgba-emu/mgba/issues/2131) — historical
  Hamtaro name-entry regression report; scene rationale, not Gamebloke evidence.
- [mGBA issue #2310](https://github.com/mgba-emu/mgba/issues/2310) — related
  HBlank timing discussion and fix reference; not a hardware oracle for this
  project.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `gbl_v1_advance` accepts a guest-cycle budget and timed logical input, and
  reports guest-terminal and unit-limit outcomes separately. Its observation
  exposes profile, BIOS/cart mode, input progress, mailbox state, and master
  cycle.
- The current C17 core, `agb` profile validator, result vocabulary, and
  existing fixture/provenance checks provide the machine and evidence base.
- `scripts/verify-phase11-baseline-triage.sh` demonstrates ignored, input-bound
  receipts and careful separation between a result status and its cause.

### Established Patterns
- Start from fresh deterministic state and explicit logical input. Guest time,
  host time, machine observations, and host failures are separate evidence.
- Validate all declared input extents and identities before guest execution.
  Keep local-only content out of public CI unless that environment's fixture
  rights and provenance are independently reviewed.
- Use semantic checkpoints alongside byte-level artifact checks. Neither a
  repeatable hash nor agreement with another emulator alone proves hardware
  accuracy or broad compatibility.

### Integration Points
- A local preflight/probe consumer can build on
  `include/gamebloke/gamebloke_v1.h` and `src/api_v1.c`, then bind results to
  the existing `profiles/agb.json` and evidence conventions.
- Existing local scripts primarily cover the generated Playable 0 diagnostic;
  they do not implement a retail-content preflight or retail probe receipt.
- Keep probe records and captures under ignored local storage, with public
  script output free of private paths and identifying receipt data.

</code_context>

<specifics>
## Specific Ideas

- Keep the ordinary gameplay-route result and the Hamtaro hard-scene result
  independent, as specified in the approved milestone scope.
- The mGBA Hamtaro report explains why to probe that scene; do not copy its
  diagnosis or timing assumptions into a Gamebloke result.
- Existing scope discovery reports that all three USA candidates passed a
  metadata preflight, while guest behavior remains unknown. Treat this as a
  prior source observation, not as a result of Phase 24.

</specifics>

<deferred>
## Deferred Ideas

- BIOS, backup-device, and new machine-profile work remain out of scope unless
  a concrete prerequisite triggers an owner scope decision.
- Live RetroArch launch, normal-speed qualification, and subjective playability
  remain Phase 26 work and its existing human gate.
- Public CI use of retail bytes or private receipts remains prohibited; any
  future recurring fixture needs environment-specific provenance and permitted
  use review.

</deferred>

---

*Phase: 24-bounded-retail-triage*
*Context gathered: 2026-11-26*
