# BIOS replacement route for the OSS/homebrew CI ladder

**Project:** Gamebloke  
**Researched:** 2026-12-02  
**Question:** What would a source-built replacement BIOS add to a public OSS/homebrew CI ladder, and what would Gamebloke need before it can test one?  
**Confidence:** MEDIUM overall. Current Gamebloke code and project gates are directly inspectable (HIGH); candidate build and license facts are primary-repository declarations (MEDIUM) and are not legal or clean-room determinations.

## Recommendation

Keep the existing BIOS-free, direct-start homebrew smoke as the first ladder rung. If the owner later approves replacement-BIOS use under G5, start a narrow source-built integration rung with the `gba-eval` MIT stub: it has the lowest build cost and includes a `CpuSet` handler relevant to the previously observed no-BIOS SWI stop. Treat it as a named third-party stub fixture, not as an accurate retail BIOS. Its reset handler is deliberately simple and the upstream benchmark says its own runner bypasses it, so this candidate has not independently demonstrated a complete GBA boot path.

For a later, broader replacement-BIOS rung, evaluate `emibios` first. It is the only candidate here whose upstream README explicitly targets commercial-game BIOS behavior and provides SWI tests plus a source-build path. The BIOS is LGPL-3.0-or-later, it requires Zig 0.17 and a pinned `zigimg` dependency for the default build, and its own emulator-backed tests exercise emibios rather than Gamebloke. Build it from a pinned source revision and load that output in Gamebloke before claiming any result. Do not substitute a release binary.

`Cult-of-GBA/BIOS` is a third option when MIT terms and ARM-assembly simplicity outweigh test coverage. Its maintainers explicitly say high accuracy is not a goal, list unfinished work, and publish no self-test command in the README. It is a weaker primary ladder candidate than the MIT `gba-eval` stub for one bounded SWI check, and weaker than emibios for a broad boot experiment.

This is an evaluation recommendation only. The supplied wording asks for research on the OSS/homebrew ladder; it does not expressly authorize building or running a replacement image, adding a provider/profile, or using a replacement as a CI fixture. G5 therefore remains unresolved. The exact G5 wording names emibios and Cult-of-GBA; whether the newer third-party `gba-eval` stub falls within that gate is not stated. Preserve the gate for all three until the owner decides. G4 also remains open for Gamebloke-authored BIOS-stub code.

## Facts and inferences

### Current Gamebloke boundary — project observation (HIGH)

- [`profiles/agb.json`](../../../profiles/agb.json) is profile `agb` v16, `boot: direct-start`, `bios_provider: none`, and `cart.kind: rom-only`.
- [`src/bus.c`](../../../src/bus.c#L77) classifies `0x00000000–0x00003fff` as the BIOS region. The machine has no BIOS byte array; BIOS reads and writes currently resolve to the `BIOS_ABSENT` outcome ([`src/bus.c`](../../../src/bus.c#L378), [`src/bus.c`](../../../src/bus.c#L464)).
- Reset clears state and sets `execution_address` to `0x08000000` in [`src/machine.c`](../../../src/machine.c#L5683). This is the current direct-start policy, not a BIOS boot sequence.
- The CPU exception plan identifies reset vector `0`, SWI vector `8`, IRQ vector `24`, and other exception vectors, but records no-BIOS stop reasons before a vector fetch ([`src/cpu.c`](../../../src/cpu.c#L582)).
- The profile validator accepts only `direct-start` today ([`cmake/CheckProfile.cmake`](../../../cmake/CheckProfile.cmake#L3364)). The provider grammar already has a `replacement:<name>@<40 lowercase hex>` form, but that is metadata validation, not an image-loading or execution path ([`cmake/CheckContract.cmake`](../../../cmake/CheckContract.cmake#L106)).
- The v1 observation currently reports `bios_mode = 0` and `bios_id = "none"` ([`src/api_v1.c`](../../../src/api_v1.c#L263)). Any replacement run would need an exact provider and image identity in the result.
- v9 `BIOSX-01` defers broad BIOS-provider/profile support until route-specific evidence plus source, profile, and authority review; authored BIOS-stub code remains behind G4 ([`.planning/REQUIREMENTS.md`](../../workstreams/drill-dozer-startup-route/REQUIREMENTS.md)). Phase 28 is presently blocked before launch ([`.planning/STATE.md`](../../workstreams/drill-dozer-startup-route/STATE.md)); no v9 Drill Dozer trace establishes a BIOS blocker.

### Candidate repository facts — primary-source observations (MEDIUM)

| Candidate | License and source-build facts | What its source supports | Boundaries and costs |
|---|---|---|---|
| [`coolbho3k/emibios`](https://github.com/coolbho3k/emibios) | Its README assigns the BIOS LGPL-3.0-or-later and says tests and some tooling are MIT. `zig build` emits `zig-out/bin/gba_bios.bin`; `zig build test` runs its SWI tests; `zig build rom` creates an accuracy-test ROM. The README says Zig 0.17 is the only build prerequisite. `build.zig.zon` says package version 0.2.0, minimum Zig 0.17.0, one non-lazy pinned `zigimg` dependency and three lazy pinned emulator dependencies (GBAHawk, MesenCE, mGBA). The build script uses Zig's assembler/linking pipeline and extracts a 16 KiB BIOS image. | README describes a replacement aiming to match retail BIOS behavior, including SWI results, register/flag side effects and timing. It says the project began from Cult-of-GBA. This is an upstream project description and claim, not independent validation. The source build can produce a named image and upstream SWI checks. | Current README links release 0.2.2 while the checked package manifest says 0.2.0; pin a commit and verify the source/output pair rather than relying on the release label. Its test target may bring in optional emulator backends; inspect the exact test dependency closure before adding it to CI. The default BIOS performs a cart-header check; `-Dno-header-check=true` is a distinct modified image that accepts bad headers and is described as unsuitable for real hardware. Project gate G2 prohibits Nintendo logo bytes in committed or published fixtures, so a public diagnostic must not silently add those bytes. No binary was downloaded or run. |
| [`Cult-of-GBA/BIOS`](https://github.com/Cult-of-GBA/BIOS) | Repository `LICENSE` is MIT. `make.sh` invokes `${DEVKITARM}/bin/arm-none-eabi-as` for ARM7TDMI assembly and `arm-none-eabi-objcopy` to produce `bios.bin`. The wrapper does not pin a devkitARM version or document automated tests. | README describes a replacement written from scratch in ARM assembly and says it aims for compatibility with commercial games. That is an aim, not evidence that a given game passes. | The same README says high accuracy is a non-goal and lists remaining sound calls, BIOS-memory-read handling, and further game testing. The source build needs a separately available devkitARM toolchain and `DEVKITARM` path. The README/build wrapper do not state the output size; validate the source-built output against the selected profile's declared extent. Do not use the tracked upstream `bios.bin` as a fixture. |
| [`mechanize-work/gba-eval`](https://github.com/mechanize-work/gba-eval) BIOS stub | Its [`LEGAL.md`](https://github.com/mechanize-work/gba-eval/blob/main/LEGAL.md) assigns MIT to exactly `spec/gen_bios_stub.py` and `spec/gba_bios_stub.bin`. The Python generator is self-contained apart from Python's standard library and deterministically emits a 16 KiB image; it can also emit a C header. Use the source generator only, at a pinned revision. | The legal notice enumerates `RegisterRamReset`, `Halt`, `IntrWait`, `VBlankIntrWait`, `Div`, `DivArm`, `Sqrt`, `CpuSet`, `CpuFastSet`, `BiosChecksum`, `BitUnPack`, and an IRQ wrapper. The generator contains a `CpuSet` implementation and a reset handler that sets stacks then branches to `0x08000000`. | The legal notice says the stub does not reproduce Nintendo BIOS memory layout, multiboot, or other identifying behavior. The generator comments say the upstream benchmark's `skip_bios` option bypasses its reset code. The generator header advertises 27 SWI handlers while `LEGAL.md` lists a smaller subset; reconcile that inventory at the pinned source before describing coverage. It is a cheap SWI/reset-vector plumbing fixture, not evidence of a complete BIOS startup or accuracy. Do not clone/build/run the broader benchmark: its reference emulator and harness introduce separate GPL and tool costs unrelated to the stub. |

The repositories above are the sources of their own license, feature, and build claims. Those claims do not establish that a candidate is “clean” or “cleared,” and a matching digest establishes only artifact identity. G5 reserves any such judgment to the owner.

### Current project gates — project-record observation (HIGH)

The owner-gate table in [project research](../SUMMARY.md#owner-gates) says G5 covers replacement-BIOS use for emibios and Cult-of-GBA; a pinned emibios differential fixture was the recommended default, and any “clean” or “cleared” characterization is owner-only. It says G5 blocks any replacement-BIOS fixture or claim and should be decided before the first such fixture. G4 separately gates authoring a project BIOS stub from documented behavior. The current task authorizes this evaluation and report, not an image build or fixture use. The applicability of G4 to importing a third-party MIT stub, and G5 to the `gba-eval` source, is not resolved by those older gate descriptions. Safest reading: neither gate is waived.

## What a source-built replacement test could prove

With a pinned upstream commit, an explicit toolchain and dependency lock, a rights-reviewed generator source, and a non-redistributed build output, one bounded Gamebloke integration test could establish that:

1. the selected source revision and toolchain build an image with a recorded size and digest;
2. Gamebloke admits that exact image under a named replacement profile, maps its bytes into BIOS fetch/read addresses, and refuses malformed or mismatched images without partial machine-state mutation;
3. a fresh machine enters the selected reset path, executes that candidate's reset vector, and reaches the diagnostic cartridge entry;
4. a named guest call such as SWI `0x0b` executes the image's `CpuSet` code and produces the fixture's semantic memory marker, with guest progress, stop reason, and cycle bound reported separately;
5. repeated fresh-state runs of that exact source/image/profile/input tuple are deterministic.

That result would prove execution of the named replacement image and fixture through Gamebloke. It would not prove equivalence with Nintendo's BIOS, broad compatibility, commercial-game compatibility, physical hardware behavior, legality of redistribution, or that a candidate is clean/cleared. `emibios`'s `zig build test` proves only its own chosen tests against its selected backend; it does not prove Gamebloke runs those behaviors.

Use an original, source-controlled diagnostic cartridge with a documented source and license. It should boot without saves, BIOS dumps, commercial ROMs, or Nintendo logo bytes. If the selected replacement requires a logo-valid header, either defer that candidate under G2 or explicitly test a documented no-header-check build as a separate, less representative provider; do not smuggle logo bytes into the fixture. A valid video frame may be recorded as a separate output if the diagnostic exercises the PPU, but a BIOS/SWI test can use a semantic guest marker and need not claim video behavior.

## Gamebloke changes required before any such test

No changes are authorized by this research. If separately approved and added to a future scope, the design needs at least:

1. **Provider input boundary:** a host-side source-build step that writes to a task-owned temporary path, verifies the expected output extent/digest and license notices, and passes an immutable byte span into the canonical machine. Do not place filesystem access in the deterministic machine. Validate the full size and identity before any allocation or state mutation; define refusal status and unchanged-state postconditions.
2. **BIOS memory and bus behavior:** storage for the accepted image; bounded mapping for the `0x00000000–0x00003fff` BIOS aperture; instruction fetch and data-read paths that consume the image; writes that cannot mutate it; and a separately sourced policy for BIOS protection/open-bus reads. Current profile data calls BIOS protection unmodeled, so image mapping alone cannot claim this behavior.
3. **Reset and exception execution:** a distinct BIOS boot policy and reset entry at the chosen reset vector, plus vector fetch/execution for SWI and any IRQ/exception handlers exercised by the fixture. The current reset initializes PC to the cartridge, and current exception handling terminates before the vector fetch. Establish initial mode, stack, register, exception return, and handoff expectations from appropriate technical sources or explicitly label the selected subset as candidate-only/project policy.
4. **SWI behavior through machine code:** no host HLE shortcut if the claim is that Gamebloke runs the replacement image. The ARM/Thumb interpreter, exception entry/return, bus, timing, and relevant device behavior must execute each BIOS routine. For `CpuSet`, test copy/fill, unit width, count, alignment, register/flag side effects, and memory protection cases covered by the chosen fixture; a PC moving beyond SWI is not enough.
5. **Profile and result identity:** retain `agb` direct-start/no-BIOS as its current explicit policy and add a separate versioned profile for a BIOS boot. Update validation beyond `direct-start`; bind `bios_provider`, exact upstream revision, build recipe/toolchain, output digest, BIOS size, boot path, cartridge fixture identity, and profile version in runner/API/Libretro results. Existing provider string grammar alone does not deliver these semantics.
6. **Independent controls and evidence:** test the existing no-BIOS stop, a valid source-built candidate, truncated/oversized image rejection, wrong identity rejection, and state preservation on refused input. Assert reset entry, cart handoff, guest progress, the named SWI result, and deterministic bounded execution. Keep raw BIOS output ephemeral in public CI and never package/upload it unless the owner separately authorizes that distribution.

The expected change is a machine/API/profile feature, not a build-only fixture addition. The existing C17/CMake tree can invoke an external pinned build command, but choosing emibios adds Zig and a Zig-fetched dependency; choosing Cult adds devkitARM; choosing the MIT stub requires Python 3 only. Avoid adding their language toolchains as a runtime dependency of Gamebloke.

## Suggested ladder after explicit approval

| Rung | Candidate and evidence | Decision boundary |
|---|---|---|
| 1. Existing baseline | BIOS-free direct-start generated/homebrew diagnostic; loader, guest semantics, and output contract only. | Already matches `agb` v16; does not exercise BIOS code. |
| 2. Minimal BIOS integration | Pinned `gba-eval` generator source → ephemeral 16 KiB image → Gamebloke BIOS profile → original diagnostic for reset-vector and `CpuSet` witness. | Needs an explicit G5 decision for this new candidate and a ruling on whether importing it implicates G4. Describe its limited stub behavior exactly. |
| 3. Broad replacement differential | Pinned emibios source build, isolated no-logo diagnostic policy, Gamebloke execution, exact source/image/profile binding, and named SWI or handoff comparisons. | Needs G5 approval, exact LGPL/output/license review, G2-compatible cart setup, and a source-grounded profile/boot design. Do not use emibios's own test result as Gamebloke evidence. |

Keep Cult-of-GBA as an optional alternative only if its simpler MIT/ARM-assembly path answers a specific gap that the smaller MIT stub or emibios does not. Do not test all candidates in parallel: first source-build one approved image, establish the Gamebloke/provider boundary, and replay the same fixture before widening the ladder.

## Open decisions

- **G5:** Owner approval for a named replacement BIOS fixture/use is still required. Current wording supports research only. Does the owner want to authorize one pinned source-built MIT stub for the public homebrew CI rung, or only continue evaluation?
- **G4 classification:** The recorded gate is for Gamebloke-authored stub code. Whether importing or adapting the `gba-eval` third-party stub satisfies that gate needs an explicit interpretation; do not assume third-party source removes the gate.
- **G1 packaging/license:** Gamebloke has no root `LICENSE` file in the current checkout, and project research records the project license as undecided. `gba-eval` and Cult advertise MIT for their BIOS sources; emibios's generated BIOS is LGPL-3.0-or-later. Decide project and artifact distribution policy before publishing build outputs or packaging the replacement.
- **G2 header/logo:** Public fixtures must not contain Nintendo logo bytes under the current owner decision. A default emibios boot test may require a valid header; its no-header-check build is a separately identified variant and weaker boot evidence.
- **Route evidence:** v9 has no Drill Dozer trace because Phase 28 is blocked. The OSS/homebrew ladder may be a separate milestone scope; this research does not amend v9 requirements or roadmap.
- **Pinning:** Sources were reviewed at `main`/`master` pages on 2026-12-02, not at a recorded commit SHA. Any approved use still needs an immutable commit, exact license/source manifest, build output digest, and permitted-use record.

## Sources

### Candidate primary sources

- [emibios README](https://github.com/coolbho3k/emibios/blob/main/README.md)
- [emibios build graph](https://github.com/coolbho3k/emibios/blob/main/build.zig)
- [emibios package manifest](https://github.com/coolbho3k/emibios/blob/main/build.zig.zon)
- [emibios license texts](https://github.com/coolbho3k/emibios/blob/main/LICENSE)
- [Cult-of-GBA README](https://github.com/Cult-of-GBA/BIOS/blob/master/README.md)
- [Cult-of-GBA source build script](https://github.com/Cult-of-GBA/BIOS/blob/master/make.sh)
- [Cult-of-GBA license](https://github.com/Cult-of-GBA/BIOS/blob/master/LICENSE)
- [gba-eval BIOS legal notice](https://github.com/mechanize-work/gba-eval/blob/main/LEGAL.md)
- [gba-eval BIOS generator source](https://raw.githubusercontent.com/mechanize-work/gba-eval/main/spec/gen_bios_stub.py)
- [gba-eval ABI BIOS address contract](https://github.com/mechanize-work/gba-eval/blob/main/spec/ABI.md)

### Gamebloke project sources

- [`agb` profile](../../../profiles/agb.json)
- [v9 requirements](../../workstreams/drill-dozer-startup-route/REQUIREMENTS.md)
- [v9 roadmap](../../workstreams/drill-dozer-startup-route/ROADMAP.md)
- [project state](../../workstreams/drill-dozer-startup-route/STATE.md)
- [G4/G5 owner gates](../SUMMARY.md#owner-gates)
- [prior BIOS replacement note](../GBA-BIOS-REPLACEMENTS.md)
