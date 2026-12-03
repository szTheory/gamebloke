# v10.0 Milestone Context: OSS and Homebrew Compatibility Ladder

## Owner direction

On 2026-12-02, the owner asked to continue using different open-source and
homebrew GBA software until additional cases reach diminishing returns for
reducing uncertainty about commercial-game behavior.

## Accepted scope

- Keep the BIOS-free `agb` direct-start / ROM-only profile as the active test
  profile for this ladder.
- Finish the source-built modern rkanoid route already in progress, then admit
  another game or targeted guest test only when it adds a distinct,
  observable behavior or recurring failure class.
- Require each fixture to have pinned source and build inputs, exact output
  digest, declared license and notices, BIOS requirements, save/peripheral
  behavior, and permitted-use record before public CI admission.
- Prefer semantic guest progress with deterministic timed input, byte-level
  outputs, and a meaningful negative control. Keep frame/hash agreement as
  repeatability or integration evidence where it is not an independent
  semantic oracle.
- Measure recurring-CI value and critical-path cost. Stop adding fixtures when
  the next candidate repeats existing behavior, lacks an observable result,
  cannot satisfy fixture gates, or has no named gap to target.

## Explicit boundaries

- This is separate from v9.0 Drill Dozer, which remains blocked before launch.
  It does not satisfy commercial-route requirements or authorize GUI use.
- No commercial ROMs, BIOS files, saves, or unlicensed inputs in public CI.
- No BIOS provider/profile, replacement-BIOS fixture, or authored BIOS stub in
  this scope. G4 and G5 remain separate owner gates.
- A large homebrew/test-ROM pass count cannot establish that the commercial
  compatibility gap is small. Any commercial claim still needs its own
  rights-reviewed, bounded route and exact profile evidence.
- Public release, physical hardware qualification, and claims of hardware
  accuracy remain separate gates.

## Research basis

See [the synthesized ladder](../../research/v10-open-gba-compatibility/SUMMARY.md)
and its source reports in the same directory. The research reports inspect
source, profile policy, and fixture terms; they do not claim runtime outcomes
for any new fixture.
