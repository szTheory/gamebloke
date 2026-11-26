# Phase 24 Research: Bounded Retail Triage

**Date:** 2026-11-26  
**Scope:** Existing local runner, evidence boundaries, and an implementation direction for FIX-02, PLAY-04, and PLAY-05.  
**Research limit:** Read-only source and planning review. No retail image was read or executed; no build or test was run.

## Recommendation

Build the phase around the existing C runner and its deterministic, cycle-bounded execution. Add the smallest local orchestration and private receipt needed to bind each admitted probe to its actual image, input, `agb` profile, and core build. Keep the ROM and identifying evidence under ignored local storage. Run the approved metadata preflight first, then fresh-state probes in the existing order: Mario Kart first, WarioWare only after a documented suitability blocker, and Hamtaro independently.

Do not treat elapsed cycles, a raw-media digest, a timeout, or a generic runner `PASS` as proof that a named retail scene was reached. Record the nearest confirmed checkpoint using an explicit semantic observation. If the current runner cannot expose the required scene signal, plan the smallest internal observation seam; keep the public C API unchanged. A scope-expanding BIOS, backup-device, or profile requirement remains an owner decision.

## Observed in the repository

- `runner/main.c` accepts a ROM path and exactly one cycle or frame bound. It also accepts a timed input script and optional trace, raw-video, and audio outputs. The runner is built as `gamebloke-run` and is part of the existing CMake project.
- `gbl_runner_execute` copies and validates the input timeline before ROM I/O, reads and hashes the bounded image, creates and initializes a new machine, loads the image, and runs to a declared guest-cycle bound or terminal outcome. Separate CLI invocations therefore begin with fresh machine state.
- Supplying `--fixture` selects a fixture-index row and requires its expected digest, BIOS policy, and a supported result channel. Unregistered content without `--fixture` follows the local raw-image path; this must not be mistaken for a rights or fixture qualification. The private receipt, not a public fixture manifest row, must carry the owner-authorized source and permitted-use record.
- Runner results distinguish `PASS`, `GUEST_FAIL`, `GUEST_STOP`, `HARNESS_FAIL`, `TIMEOUT`, `CANCELLED`, `MISSING`, `SKIPPED`, and `REFUSED`. A cycle-budget timeout can stop before the exact budget because the next whole instruction/refill unit does not fit. Admission refusal, a guest stop, budget exhaustion, and a host-side failure must remain separate observations.
- Existing result/evidence contracts bind the ROM and timed input by digest and record guest cycles/budget. They explain that digests prove byte identity, not semantic correctness, hardware behavior, or rights. The runner does not by itself establish title source, permitted use, or the exact executable/module artifact identity needed by FIX-02.
- The current `agb` profile is version 16, direct-start, BIOS-free, and ROM-only. The existing candidate preflight recorded supported loader extents, revision byte 0, a matching logo-window digest, and valid header complement checksums; guest behavior remains unknown. These are candidate metadata observations, not playability or compatibility evidence.
- Current local runner scripts cover generated diagnostics. They do not define a retail-scene oracle. Terminal output and whole-run hashes alone cannot identify the nearest confirmed game checkpoint.

## Implementation guidance

1. **Fail closed before guest execution.** Check that the authorized input exists as a regular bounded file under the approved ignored local area; verify the expected title/revision identity metadata and current digest; validate the selected build artifact and `agb` profile identity; then validate that the exact input timeline and private receipt are present. Emit a named preflight outcome on any failure and prove the runner was not started.
2. **Bind evidence to concrete inputs.** Keep a private per-candidate record with the owner-approved source/permitted-use value, title/revision, image digest, core executable or module digest, source/build revision, toolchain identity where available, profile id/version/boot/BIOS/cart fields, backup-device status (including `unknown`), input timeline digest, cycle bound, and runner-result digest/path. Never print private paths or source details to public logs.
3. **Use fresh deterministic probes.** Fix the input timeline and machine profile for each run. Replays at progressively later checkpoints must each start from fresh state and reproduce the same timed input from cycle zero; do not imply that separately bounded runs resume one another. Keep guest-cycle bounds distinct from a host watchdog. A watchdog expiry is a host failure, not evidence that the guest reached its cycle timeout.
4. **Record semantic checkpoints, not just bytes.** Choose a low-cost, supported observation for each named checkpoint during planning. Preserve raw frame/audio hashes as supplementary repeatability evidence only. A screenshot or matching digest without a scene oracle cannot establish that the requested menu, race, or name-entry result occurred. Make unsupported or unavailable scene observation explicit rather than claiming success.
5. **Apply the route gate to evidence.** Continue with Mario Kart when its first confirmed gap fits the current profile and v7.0 scope. Switch to WarioWare only after a reproducible primary blocker makes Mario Kart unsuitable and the alternate is admitted and probed. If both routes require a specific new BIOS/backup behavior or materially broader profile work, record the evidence and stop before that work.
6. **Keep artifacts local.** Store private receipts, ROMs, saves, traces, captures, and logs only in the existing ignored local area. Do not add retail bytes or identifying private receipts to source control, public CI, or public logs. Do not add a public fixture row for owner-supplied retail content. A future CI fixture needs separate provenance and permitted-use review.
7. **Front-load cheap checks.** Run deterministic record/schema/path checks, ignored-file checks, digest and build-identity checks, and missing/changed-input negative controls before any guest probe. Keep a test/verification script on the existing shell/CMake/Python toolchain; add no dependency unless a concrete required behavior cannot be implemented clearly with existing tools.

## Automated verification direction

Provide one bounded local phase command that first validates candidate/build/input/profile bindings and refuses before execution on missing or changed inputs. Its machine-checkable output should report the selected route and reason, exact runner outcome, guest cycles versus budget, confirmed semantic checkpoint (or first blocker), and digests for the actual private inputs. Include negative controls for a missing candidate, a changed candidate digest, and a missing/stale build or input binding; assert that each leaves guest execution unstarted. Compare repeat runs from fresh state for the same timeline and bound. Keep human interpretation limited to any checkpoint for which the emulator exposes no objective semantic signal, and label that boundary explicitly.

The local command should print only sanitized status and a private-record location that is itself omitted from public logs. Reuse canonical result classifications instead of inventing a second status vocabulary. Do not add CI coverage using retail content.

## Validation Architecture

- **Existing infrastructure:** C17/CMake and the `gamebloke-run` executable; existing result serialization and shell/CMake/Python verification patterns. No additional test framework or dependency is needed for this phase.
- **Quick feedback:** deterministic preflight checks on receipt shape, ignored storage, profile/build/input bindings, and digests, followed by missing/changed-input negative controls that prove guest execution did not start.
- **Bounded guest evidence:** one fixed input timeline and fresh `gamebloke-run` invocation per probe. Record the requested bound separately from observed guest cycles and keep host watchdog status separate from the runner result.
- **Repeatability:** replay the same admitted image, build, profile, input, and bound from fresh state; compare canonical semantic observations and relevant machine-output digests, without treating matching hashes as an oracle.
- **Distinct boundary:** the local preflight/probe command verifies private-content admission and deterministic core execution. It does not qualify Libretro, installed RetroArch, physical hardware, rights beyond the owner's local authorization, or subjective playability; those belong to later phase gates.
- **Human-only evidence:** only a named scene checkpoint that cannot be observed through a supported machine-readable signal may require human visual interpretation. If so, record that observation and its evidence separately from automated run status; keep private captures local.

## Open implementation unknowns

- The exact bounded cycle values and input timeline must be selected from the first observed progress rate; no numeric effort or cycle threshold is justified by current evidence.
- No existing retail semantic checkpoint oracle is defined. Planning must establish the least invasive way to confirm each target scene or first blocker and identify whether any remaining scene judgment needs a human.
- The current metadata baseline does not establish title-specific save-device behavior. Keep backup-device status explicit and unknown until the image metadata or observed behavior supports a stronger statement.
- Confirm which private local path and candidate files are available at execution time without embedding those paths or bytes in durable planning artifacts.

## Source map

- Local implementation: `runner/main.c`, `runner/run.c`, `runner/run.h`, `runner/result.c`, `include/gamebloke/gamebloke_v1.h`.
- Existing contracts: `docs/evidence-contract.md`, `profiles/agb.json`, `docs/profile-agb.md`.
- Phase scope and rights: `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/research/V7.0-MILESTONE-SCOPE.md`, `.planning/phases/24-bounded-retail-triage/24-CONTEXT.md`.
- Existing local verification patterns: `scripts/verify-libretro-local.sh`, `scripts/verify-playable0-local.sh`, `scripts/verify-phase11-baseline-triage.sh`.
- Historical Hamtaro scene rationale only: [mGBA issue #2131](https://github.com/mgba-emu/mgba/issues/2131) and [timing discussion #2310](https://github.com/mgba-emu/mgba/issues/2310). These are not Gamebloke behavior or a hardware oracle.
