# GBA BIOS replacements as a CI fixture

**Question:** Would a source-built, open GBA BIOS replacement add useful CI
evidence after the Gamebloke homebrew direct-start smoke test?

## Recommendation

A replacement BIOS could add useful evidence, especially for the observed SWI
`0x0B` stop in the earlier commercial-route trace. It is not a small fixture
addition: Gamebloke's current `agb` profile has `bios_provider: none` and no
BIOS loading path. A BIOS-aware provider and profile require a separate owner
decision; G4 still gates authored BIOS-stub code. Do not start implementation
or change the profile from this research alone.

If that scope is later approved, `emibios` is the stronger candidate to evaluate
first. Its maintainers describe a clean-room, redistributable replacement and
provide source builds, SWI tests, and a BIOS test-ROM target. These are upstream
claims and evidence about emibios itself, not independent proof that Gamebloke
matches Nintendo's BIOS. The simpler Cult-of-GBA BIOS is MIT-licensed, but its
README says high accuracy is not its goal and lists remaining BIOS-call and
memory-read work. It may be useful for a narrow boot-path experiment, but it is
a weaker bridge to commercial behavior.

## Project observations

- `profiles/agb.json` selects `bios_provider: none`; current no-BIOS exception
  handling stops before a vector fetch. Gamebloke does not currently load or
  execute a BIOS image.
- The v9 requirements keep BIOS-provider/profile support outside scope until
  route-specific evidence and source, profile, and authority review. G4 remains
  open for authored BIOS-stub code. The local-only authorization for the
  owner's official BIOS file does not clear either gate and does not authorize
  public CI use.
- The earlier commercial-route trace stopped at Thumb SWI `0x0B`; `CpuSet` is a
  secondary-source interpretation. A replacement that handles this call may
  move that route past its first stop, but would not establish official BIOS
  equivalence or resolve any later route blocker.

## Candidate comparison

| Candidate | Primary-source facts | Value and limits for Gamebloke |
|---|---|---|
| [Cult-of-GBA/BIOS](https://github.com/Cult-of-GBA/BIOS) | README describes a from-scratch ARM-assembly replacement. The repository is MIT-licensed. Its own README calls high accuracy a non-goal and lists unfinished sound calls, BIOS-memory reads, and additional game testing. | Simple independent source-built boot fixture with a permissive license. The documented gaps make it a weak candidate for validating commercial-style BIOS calls or timing. |
| [coolbho3k/emibios](https://github.com/coolbho3k/emibios) | README describes a behavior-matched replacement, calls it redistributable, documents `zig build`, `zig build test`, and `zig build rom`, and disclaims remaining mismatches and incomplete full-game testing. It names Zig 0.17 as the build tool. `build.zig.zon` lists a Zig image dependency and lazy emulator test dependencies. The repository `LICENSE` contains LGPL-3.0, GPL-3.0, and MIT license texts, so the applicable terms for the exact source and generated BIOS need review before adoption. | More relevant to booting real-style cartridges and BIOS SWIs. Its extensive feature claims remain upstream claims; a passing emibios self-test alone would test emibios, not Gamebloke. The newer toolchain and package closure also add maintenance cost. |

The emibios author states that it is based on Cult-of-GBA and that no proprietary
retail BIOS code is intended to be included or used as reference. Treat this as
source provenance to verify at a pinned revision, not as a project rights
determination. Do not use prebuilt BIOS binaries from either repository as an
unreviewed fixture; a future CI lane should build from a pinned source revision,
record the exact output digest and notices, and discard the generated BIOS
artifact after the test.

## Verification boundary if approved

1. Add an explicit BIOS-provider profile and source-bound implementation only
   after the provider/profile decision and applicable G4 review.
2. Build a rights-reviewed replacement from pinned source in CI. Keep Nintendo
   BIOS bytes and owner BIOS files out of public CI.
3. Run a fresh generated test cartridge through the replacement-BIOS profile.
   Assert reset entry, BIOS-to-cartridge handoff, guest progress, a named SWI
   result such as `CpuSet`, a valid frame or guest marker, and deterministic
   timed input. Include no-BIOS and malformed-provider negative controls.
4. Report the exact replacement BIOS and profile. Passing this test would show
   Gamebloke runs that replacement BIOS and test cartridge; it would not prove
   equivalence to Nintendo's BIOS, compatibility with a commercial title, or
   hardware accuracy.

## Sources

- [Gamebloke `agb` profile](../../profiles/agb.json)
- [v9 requirements: BIOSX-01 and G4](../workstreams/drill-dozer-startup-route/REQUIREMENTS.md)
- [v9 roadmap: BIOS and route gates](../workstreams/drill-dozer-startup-route/ROADMAP.md)
- [Phase 24 SWI scope evidence](PHASE24-SWI-SCOPE.md)
- [Cult-of-GBA README](https://github.com/Cult-of-GBA/BIOS/blob/master/README.md)
- [Cult-of-GBA LICENSE](https://github.com/Cult-of-GBA/BIOS/blob/master/LICENSE)
- [emibios README](https://github.com/coolbho3k/emibios/blob/main/README.md)
- [emibios LICENSE](https://github.com/coolbho3k/emibios/blob/main/LICENSE)
- [emibios Zig package manifest](https://github.com/coolbho3k/emibios/blob/main/build.zig.zon)
