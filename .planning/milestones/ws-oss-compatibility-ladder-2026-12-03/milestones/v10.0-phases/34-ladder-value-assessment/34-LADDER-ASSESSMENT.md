# OSS/Homebrew Compatibility Ladder Assessment

## Outcome

The current ladder has one bounded third-party homebrew smoke route with a deliberately narrow evidence ceiling. The two Phase 32 candidates were deferred before admission; Phase 33 selected no new case. No additional homebrew fixture or CI registration is justified by the recorded evidence. Keep the existing ARM route, and revisit the LDM/Timer0 cartridge-boundary hypothesis only after all five reopening gates below are met.

| Phase | Disposition | Route or fixture passes | Receipt and verification |
|-------|-------------|-------------------------|--------------------------|
| 31 | smoke-pass | 1 | [Phase 31 receipt](../31-modern-rkanoid-route/31-RKANOID-RESULT.json); [independent verification](../31-modern-rkanoid-route/31-VERIFICATION.md) |
| 32 | deferred | 0 | [Phase 32 receipt](../32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json); [independent verification](../32-genre-distinct-homebrew/32-VERIFICATION.md) |
| 33 | no-case | 0 | [Phase 33 receipt](../33-targeted-external-test-decision/33-EXTERNAL-TEST-DECISION.json); [independent verification](../33-targeted-external-test-decision/33-VERIFICATION.md) |

All three phases record the same intended or observed profile: **agb v16, direct-start, BIOS-none, ROM-only, save-none, peripheral-none**. The canonical [agb profile](../../../../../../profiles/agb.json) is the profile source. Phase 31 observed it; Phases 32 and 33 did not execute candidates, so their profile rows are intended constraints rather than guest observations.

## Recorded behavior and evidence ceiling

**FACT — Phase 31.** `rkanoid-fast-smoke` is the only admitted candidate route. The third-party source is pinned at `b61cb1e8d6646789c833522a7d3d64adda27581a`; the modern-only raw-file lock digest is `0a9af9e29254d100338050d0eb5a98c597d004c88e0d7a806a10143dbb5a8403` (84 inputs); the fast-boot patch digest is `dab456eb1e2c3e781c183ed5481dc21db53aebc3197abdab208fa9b99a4bc701`; and the generated raw image digest is `b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`. Admission checks bind the reviewed source, lock, patch, toolchain, output, profile and fixture policy before import/build/run. The fixture record declares MIT and names its notice and license files for the permitted public-CI use. The image is raw without a standard cartridge header; logo-byte verification was not performed.

The runner recorded one smoke-route pass, not three passes and not a completed-game boot. Its three fresh guest processes were separate observations: `right`, `right-repeat`, and the `no-right` control. Each stopped at its cycle budget with no semantic mailbox witness. The two Right timelines used the same seven timed logical-input events and produced the same input-timeline digest and raw frame digest; the no-Right control used five events, a different input-timeline digest and a different raw frame digest. Each observation emitted a valid 76,800-byte frame at epoch 21. Thus replay equality and changed-input output are recorded, while the title-menu-to-gameplay witness is absent. The exact evidence ceiling is **patched-input-to-video-replay**. Original startup timing, raw-audio correctness, frontend presentation and interactive playability remain unestablished. The three cycle-budget stops and the one smoke-route pass are different units.

**FACT — Phase 32.** Both candidates stopped before materialization, build, conversion, image inspection or guest execution. The receipt records zero fixture passes, no semantic observations and no CI registration; candidate setup/build/route/workflow costs are null.

- **Solar Guard**, revision `7418bdbeccbc62366e1abd57526402990973d9a8`, remained at `source-asset-and-build-admission`. Mission 1 describes a player laser collision destroying orbital junk and decrementing the remaining-object count. This is a source hypothesis, not a selected or observed scenario. The source README declares GPL-3.0 for original source/assets, but the third-party art-to-credit map and exact package notices are incomplete. Tracker audio may embed OpenMPT example samples and/or Windows GM.DLS without resolved redistribution terms. Butano, compiler/toolchain, Make, Python and converters are unpinned; generated header/logo, direct-start, dependency startup, save-none and device behavior are unverified. Reopening requires reviewed package/asset terms, pinned inputs, reviewed startup/profile paths, two matching clean builds, and then a source-grounded Mission 1 marker with a same-prefix no-fire control.
- **Microjam Ghost Capture**, revision `26a0067d5117828f89503644740a616d9f4e73f1`, stopped at `profile-admission`. A moving-target grab plus capture marker/no-grab control is only a behavior hypothesis. While game-specific graphics and audio credits declare CC0, the framework's exact package terms/notices remain unresolved and build dependencies are unpinned. The framework reads SRAM and can clear it and write initialization data before game selection, which conflicts with save-none. Framework randomness affects initial placement and sound timing. No separately reviewed single-game path proves no SRAM or unsupported-device access or deterministic setup preserving grab semantics. Reopening requires a reviewed no-SRAM single-game path, exact terms and pinned build inputs, deterministic setup, matching clean builds, and a source-grounded capture marker with a no-grab control.

**FACT — Phase 33.** The receipt records `no-case`, zero fixture passes, zero new recurring cases, no selected case, and no CI registration. No candidate was materialized, built, converted, generated, run or admitted; guest, input, raw audio/video, replay, semantic result, host presentation and candidate costs are absent. The Phase 32 deferrals were carried forward without retesting. Its documentary accounting control is not a guest or hardware control.

The pinned NBA `bus/128kb-boundary` case at `fbc99140e06f083c0a47612467cfbb02470e56dc` is a **conditional future hypothesis**: an ARM LDM from IWRAM measured with Timer0 while DMA and reads cross a Game Pak window and 128-KiB boundary. Existing local `bus.waitcnt.boundary` checks quote byte, halfword and word reads before/at/after 128-KiB thresholds across all three windows; CPU block-transfer checks cover component behavior; a determinism check has a synthetic DMA transition near `0x08020000` under different WAITCNT settings. These are adjacent component checks, not the combined guest LDM/Timer0 result. The NBA source's hard-coded Timer0 counts have no established independent provenance, so they cannot serve as their own oracle. The full startup and unpinned `devkitARM`/`gba_rules`, `libgba`, `libmm` and shared-helper paths do not establish the exact BIOS-none/save-none/peripheral-none profile. The precise package, notices, generated header/logo and output-use terms are unverified; the case supplies no machine-readable semantic result or meaningful failing guest control. No candidate cost or result was measured.

The other pinned NBA cases do not fill the gap. `ppu/dispcnt-latch` overlaps the local `ppu.latch` component coverage and invokes `VBlankIntrWait`/SystemCall(5) with interrupt-driven behavior, so it fails the current BIOS-none profile. `dma/latch` overlaps local `dma.latch` coverage and would choose a side of the still-open `disp-dma-latch` dispute without independent expected-value provenance. Neither has complete build/profile/package/result/control evidence.

Phase 33 also reviewed three secondary options. Pinned `jsmolka/gba-tests` duplicates existing ARM/Thumb/memory guest coverage, retains two named UNPREDICTABLE stops, and is local-only because embedded Nintendo logo bytes are not licensed for redistribution. `mgba-emu/suite` is a combined interactive image with BIOS/SWI, SRAM, SIO and device paths outside the current profile. `gba-eval` is a broad WebAssembly-ABI differential grader with per-ROM rights, an adapter/harness requirement, and Mesen2 output that is not an independent hardware oracle; its project-reported suite durations are not Gamebloke candidate or marginal-CI measurements. None was admitted or run.

## Cost record

| Item | Classification | Recorded seconds | Provenance |
|------|----------------|------------------|------------|
| Phase 31 full local ARM workflow | Measured | 114.87 | Fixed HEAD `a0672e548adc47b087c2704e6456da3bb7cec1f2`, Darwin arm64; local `cmake --workflow --preset diagnostics-arm`. |
| Phase 31 configure/build combined | Derived | 2.51 | 114.87 workflow wall minus 112.31 CTest and 0.05 inventory post-check; configure/build were not timed separately. |
| Phase 31 CTest elapsed | Measured | 112.31 | Two-job diagnostics-arm CTest run. |
| Phase 31 inventory post elapsed | Measured | 0.05 | Successful inventory post-check, 1/1. |
| Phase 31 CTest/post combined | Derived | 112.36 | Sum of the CTest and inventory post-check components above; this overlaps the full workflow. |
| Phase 31 route inside full run | Measured | 18.2752 | Selected route's JUnit timing inside the 114.87-second workflow. |
| Phase 31 admission inside full run | Measured | 5.406 | Admission-control JUnit timing inside the 114.87-second workflow. |
| Phase 31 serial diagnostics setup | Measured | 53.72 | Separate serial diagnostic setup timing, not an extra workflow component. |
| Phase 31 separate source import | Measured | 4.18 | Separate import-only timing with a new scratch destination; not a standalone candidate route cost. |
| Phase 31 targeted route | Measured | 20.7739 | Separate targeted retest at the reviewed source HEAD. |
| Phase 31 targeted admission | Measured | 5.27279 | Admission controls in that separate targeted retest. |
| Phase 31 targeted CTest wall | Measured | 26.06 | The complete separate targeted retest wall, including route and controls. |
| Phase 31 stopped earlier workflow | Measured | 105.95 | Earlier moving-HEAD attempt stopped before the route and failed; not a successful-route cost. |
| Phase 31 full workflow setup | Unmeasured | — | Receipt value is null. |
| Phase 31 configure alone | Unmeasured | — | Receipt value is null. |
| Phase 31 build alone | Unmeasured | — | Receipt value is null. |
| Phase 31 artifact | Unmeasured | — | Receipt value is null. |
| Phase 31 hosted | Unmeasured | — | No hosted job ran. |
| Phase 32 candidate setup/build/route/workflow | Unmeasured | — | Both candidates stopped before materialization or execution. |
| Phase 33 candidate setup/build/route/workflow | Unmeasured | — | No candidate was admitted or executed. |
| Candidate marginal CI | Unmeasured | — | No new candidate or CI case was added. |
| Phase 32/33 hosted | Unmeasured | — | No hosted candidate job ran. |

The full run used the existing `diagnostics-arm` build tree and host-locked toolchain; the 84 locked source inputs were fetched fresh, and the guest build and three processes were fresh. Host compiler: Apple clang 21.0.0; guest compiler: xPack GNU Arm Embedded GCC 15.2.1-1.1. The workflow used two CTest jobs and passed all 553 tests with zero failures or skips; its inventory post-check passed 1/1. The worktree contained unrelated pre-existing Libretro identity/evidence-contract edits, which are not attributed to this route.

The separate 26.06-second targeted retest, 53.72-second serial setup, and 4.18-second source import are separate timing scopes. JUnit per-test route/admission timings sit inside the full 114.87-second workflow. The 112.36-second CTest/post aggregate overlaps its 112.31- and 0.05-second components. Do not add these values to infer marginal wall time or a synthetic total. The earlier 105.95-second attempt stopped before the route after its reviewed HEAD changed during setup. Phase 32's prior-phase 37-test regression gate is not a candidate result or candidate cost; Phase 33's documentary validator likewise provides no candidate result or cost. GSD work duration and upstream harness estimates are outside fixture/workflow accounting.

## Stopping rule and reopening conditions

**INFERENCE —** The Phase 31 route covers a useful third-party source-build plus bounded input-to-frame-replay path. The Phase 32 homebrew hypotheses have not cleared rights, reproducibility and profile admission; the Phase 33 NBA lead has a potentially distinct LDM/Timer0 integration signal but currently lacks exact-case admission and a trustworthy expected result. Overlap with named local component checks, the absence of an admitted named gap, the NBA case's unproven expected-value provenance, and failed or incomplete admission are separate reasons to stop. This evidence does not justify another fixture or recurring CI case now.

**RECOMMENDATION —** Keep the current ARM route unchanged. Treat `bus/128kb-boundary` only as a future hypothesis. Reconsider it only when all five conditions are satisfied:

1. Name the distinct failure class and pin the exact case source, dependencies, compiler/toolchain, startup and recipe, including `devkitARM/gba_rules`, `libgba`, `libmm` and shared helpers.
2. Prove exact `agb` v16 direct-start, BIOS-none, ROM-only, save-none and peripheral-none fit across full startup/runtime paths.
3. Review exact package contents, notices, source/output terms and permitted use, generated header/logo identity, and traceable independent expected-value provenance.
4. Provide a source-grounded machine-readable semantic result and meaningful failing guest control that preserves the measured behavior.
5. Only after admission, run a fresh bounded route with separate applicable raw bytes and deterministic replay; measure setup, build, route and complete workflow, and show the cost is justified by the distinct signal in the existing ARM lane.

LDM/Timer0 remains a conditional source hypothesis until then. The current Phase 33 record is a decision not to admit a candidate, not a negative guest result.

## Remaining unknowns and owner gates

**UNKNOWN — machine and fixture evidence.** The Phase 31 title-menu-to-gameplay semantic event, original startup timing, audio correctness, frontend presentation and interactive playability remain unknown. Solar Guard's package/assets, build/startup/profile and semantic-control facts are unresolved; Ghost Capture's framework startup/SRAM path, deterministic scenario, package/build and profile facts are unresolved. Phase 33 has no NBA guest result, input, raw output, replay, candidate cost or independently sourced Timer0 expected-value oracle. Other GBA hardware behavior remains qualified only by the recorded local evidence; a route pass, title screen, digest or differential agreement alone does not establish broad compatibility or hardware accuracy. The Drill Dozer startup route remains independently blocked and was not retested here.

**OWNER GATES — separate prerequisites and authority.**

- **BIOS/provider or authored BIOS:** separate G4/G5 decisions remain. Review source, exact profile, provider and license, plus the BIOS/result contract before any such work; Phase 34 grants no BIOS or BIOS-stub implementation authority.
- **Commercial title:** a rights-reviewed title and bounded evidence under an exact profile require owner-provided rights authority and the approved local test scope. This report authorizes no commercial-title test or public CI use.
- **Publication:** requires rights, package readiness, qualification and explicit publication authority. No release or publication occurred.
- **Physical hardware:** independent physical evidence requires separate owner authorization and a named behavior tied to that evidence. No hardware qualification occurred.

This assessment makes no estimate of the size of the commercial compatibility gap.
