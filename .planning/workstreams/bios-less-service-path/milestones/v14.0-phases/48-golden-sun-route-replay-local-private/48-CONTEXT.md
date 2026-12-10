# Phase 48: Golden Sun Route Replay (local/private) - Context

**Gathered:** 2026-12-09
**Status:** Ready for planning

<domain>
## Phase Boundary

Run one owner-authorized local, fresh-state, timed-input Golden Sun replay under
the `agb-hle` profile, advancing past the Phase 44 Thumb SWI 0x0B stop at PC
0x08006864 and naming the next stop. Record loader admission, guest stop reason,
valid-frame status, save access, and presentation as separate fields. The replay
stays local and private: no Golden Sun content, BIOS bytes, or private artifacts
enter tracked content or public CI. No playability, compatibility, accuracy, or
presentation claim.

</domain>

<decisions>
## Implementation Decisions

### Replay environment and input
- Run the current native build on this host (not the Docker lane), recording the
  build commit and host/toolchain. The evidence ceiling is "one build/host".
- Use a valid timed input script with zero events (`input_timeline.kind: script`,
  digest recorded). This preserves the exact Phase 44 route that reached the SWI
  0x0B stop at 34,935 cycles while satisfying "timed input".
  — **Reversibility:** costly — the environment and input shape are part of the
  replay evidence, but a re-run can supersede it.
- Fresh machine state per run; no save access; the runner is rom-only.

### Evidence and privacy
- The tracked record is `48-REPLAY.md` and names the file, profile, build, and
  behavior. The Golden Sun ROM SHA-256 stays only in the ignored private evidence
  (`private/phase48-golden-sun/...`); the tracked record omits it. No ROM bytes,
  BIOS bytes, trace dumps, or private paths enter tracked content.
  — **Reversibility:** costly — tracked history is public; removing a digest later
  does not unpublish it. The roadmap's default is private-only.
- The record separates loader admission, guest stop reason (the next named stop),
  valid-frame status, save access (expected none), and presentation (headless, not
  observed).
- If the next stop falls outside the implemented HLE subset, the record stops
  there without inference or a playability claim.

### Decided autonomously
- [Run] Q: "How is the replay invoked?" → Selected: "`gamebloke-run` with `--profile profiles/agb-hle.json`, the Phase 44 cycle budget, an input script, and exception trace" — a local command.
- [Evidence] Q: "Where does the private evidence live?" → Selected: "ignored `private/phase48-golden-sun/` with the result JSON and trace" — private-only.
- [Gate] Q: "How is the tracked record checked?" → Selected: "a hermetic text gate that requires the required fields and forbids ROM/BIOS digests, private paths, and binary content" — test-only.

### Claude's Discretion
- The exact trace mask, cycle budget within the Phase 44 budget, private evidence
  file names, and the next-stop label wording.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `runner/run.c` — `--profile` reader and `claim.bios_provider`; `--input-script`
  (empty script valid); `--trace-mask`, `--trace-capacity`, `--trace-output`.
- Phase 44 evidence: `private/phase44-golden-sun/evidence/attempt-3.json` — the
  stop at `no-bios-swi`, 34,935 cycles, 265 instructions, budget 33,707,520,
  `input_timeline.kind: none`.
- `scripts/golden-sun/` — the Phase 44 Docker lane and controls (not used this
  phase; native build chosen).
- `runner/result.c` — result fields: `fixture.ran`, `status`, `reason`,
  `claim.bios_provider`, `semantic`, `time`, `phase8`, `phase10`/frame fields.
- `profiles/agb-hle.json` — `bios_provider: hle:cpuset`.

### Established Patterns
- Local/private commercial runs are agent-authorized under
  `private/owner-roms/gameplay-test/`; evidence stays ignored.
- Tracked commercial-route records omit the ROM digest and bytes.
- Guest progress, emulated time, logical input, frame validity, save access, and
  presentation are separate observations.

### Integration Points
- `private/phase48-golden-sun/` (ignored evidence).
- `48-REPLAY.md` + a hermetic text gate.
- `runner/` CLI (no source change expected unless a recording gap is found).

</code_context>

<specifics>
## Specific Ideas

- Phase 44 route: Thumb SWI 0x0B at PC 0x08006864 after 265 instructions /
  34,935 cycles, budget 33,707,520 cycles, no backup-region access in 12,118
  trace records up to the stop.
- The replay must advance past that stop under `agb-hle` and name the next stop.
- The owner's black-screen observation is not a measurement; presentation remains
  not-observed (headless).

</specifics>

<deferred>
## Deferred Ideas

- Playability, compatibility, accuracy, real-time, presentation qualification.
- Other BIOS services (v2).
- Save/backup media and save support.
- Evidence-ceiling docs, CI recalibration, audit — Phase 49.

</deferred>
