# LibFuturo fit against the installed Gamebloke consumer

This is a local contract-fit assessment based on the relocated Gamebloke C17
consumer and a read-only inspection of the adjacent LibFuturo source checkout.
It does not adopt LibFuturo, modify its contract, qualify hardware, or establish
package availability, distribution rights, or a Playstead integration.

## Evidence identity

- **Exact command:** `sh scripts/check-installed-consumer.sh --negative-controls --check-fit`
- **Gamebloke evidence:** normalized receipt at
  `build/phase21-local/evidence/20261124T081236Z-34960/proof.json`; SHA-256
  `645f8466cd04189c174fe6df47046882fe74e65b8fceb62c4850d30882430651`.
  Six successful runs across the original and final consumer revisions
  produced identical normalized receipts. The final run took 20 seconds.
- **Gamebloke consumer revision:**
  `7161d87af8c1205243869a9986ec100990608736`.
- **Diagnostic source:** `tests/fixtures/phase21_diagnostic.c`, source revision
  `df81ca48fccb276f828d1cf70d6acbaa88d82b27`, SHA-256
  `1b489e35ef9f62cc8ad82470f67b28f172d29c091763b827ca8f1adeb17d9b25`.
- **Diagnostic identity:** 1,024 bytes, SHA-256
  `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`;
  profile `agb` v16, direct start, no BIOS, ROM-only cartridge, hardware
  qualification `unknown`. The fixture is authorized for this local Phase 21
  verification only; no public license or redistribution right is asserted.
- **Measured toolchain:** Apple clang 21.0.0, target
  `arm64-apple-darwin25.6.0`, CMake 4.4.3, Ninja 1.13.2, macOS arm64. The
  consumer and fixture generator use the host compiler; no ARM toolchain build
  is part of this evidence.
- **Raw observations:** 200,000 requested core units with a 300,000-cycle
  ceiling reached a guest terminal at cycle 197,285 after 17,957 retired
  instructions. The result contains 385 pre-PWM stereo frames (1,540 bytes) at
  32,768 Hz and a 76,800-byte BGR555LE frame. Literal pixels were
  `0x001f`, `0x03e0`, and `0x0000`; samples at cycles 4,096 and 8,192 were
  `(8192, -6144)`. A separate fresh timing control moved the A event from cycle
  1,024 to 1,536 and observed guest `FAIL` with final logical mask 2.
- **Refusal observations:** a positive 2,048-cycle budget completed a separate
  128-unit probe at cycle 1,214 and captured two audio frames. The 200,000-unit
  request with that same budget returned `work_exhausted`, committed zero
  cycles, preserved the complete public observation and result/audio canaries,
  then matched a clean full-run retry. The other refusal statuses and retries
  are recorded in the normalized proof. The positive probe also checks the
  echoed request, cycle arithmetic, and agreement between returned and public
  cycle and retired-instruction observations.
- Frame/audio SHA-256 values and the normalized receipt digest establish byte
  identity and repeatability; the guest mailbox, literal samples/pixels,
  refusal predicates, and retry comparisons are the behavioral evidence.

### Inspected LibFuturo checkout

The read-only inspection used the adjacent local checkout at `../libfuturo`, HEAD
`4177a43e67312e2db88ab21cba13aa7350063105`. The checkout is dirty. Among the
reviewed paths, the worktree versions of the public header, Muhtari and
GabbaBoy profile documents, and their adapters are modified; the shared
contract, source profile dispatch, and synthetic/Nesturbator profile references
are clean. The checkout also contains unrelated owner work outside the paths
listed below; no unrelated diff was copied or used as evidence.

The profile availability statement below is about source declarations and
dispatch in this inspected checkout, not a built binary or an installed package.
The source dispatch recognizes `synthetic-v1`, `nesturbator-ntsc-v1`, the
compile-guarded Muhtari profiles, and the compile-guarded GabbaBoy profiles.
There is no `agb` or GBA profile declaration in that registry.

<!-- fit-binding:start -->
normalized_proof_sha256=645f8466cd04189c174fe6df47046882fe74e65b8fceb62c4850d30882430651
fixture_sha256=761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339
fixture_source_commit=df81ca48fccb276f828d1cf70d6acbaa88d82b27
fixture_source_sha256=1b489e35ef9f62cc8ad82470f67b28f172d29c091763b827ca8f1adeb17d9b25
gamebloke_revision=c6751737abf4fe081a7b669580f7c5c31e7374ab
consumer_source_sha256=1afced481fb1dc1999637f51b9411b981fa53513ad6b0f9936a3c270c5dd6bb3
public_header_sha256=934f9a016df562ce3167579e542c29ddabc61ba4cc60de68f2d1a8b4e924c750
profile=agb/16;boot=direct;bios=none;cartridge=rom-only;qualification=unknown
toolchain_compiler=Apple clang version 21.0.0 (clang-2100.1.1.101)
toolchain_target=arm64-apple-darwin25.6.0
toolchain_cmake=cmake version 4.4.3
toolchain_ninja=1.13.2
libfuturo_checkout=../libfuturo (adjacent local checkout)
libfuturo_head=4177a43e67312e2db88ab21cba13aa7350063105
libfuturo_relevant_status=M docs/gabbaboy-profile.md|M docs/muhtari-profile.md|M include/libfuturo/libfuturo.h|M src/gabbaboy_adapter.c|M src/muhtari_adapter.c
file_sha256|docs/contract.md|dab2463445469956236e85a460ae9a9bc1a5b0ceda14e1653f06bb47deb320bc
file_sha256|docs/gabbaboy-profile.md|1861b08d10fd6c693a8e7500579fb64c2def295a7ca50b231d3402c7c8c98f88
file_sha256|docs/muhtari-profile.md|b8e79b6e8135a0632d6899560ca39a461d59f2128f1aac1f1fa060d55e9f3157
file_sha256|docs/nesturbator-profile.md|3d415c847ccaf3b0b3a6282955391e594923a8369b377603c65608e0ae75e38c
file_sha256|docs/synthetic-profile.md|eb5810cc8ae710b56f99aa6d3b3fe18d088ef66e362162e1614bc5e7199603fd
file_sha256|include/libfuturo/libfuturo.h|f02dfea378c724a1ba752ec262604d2c937cb6140f155889e5314dcc18d4bc9c
file_sha256|src/gabbaboy_adapter.c|7b5f86a84fc52dd42a9003b043609177b7059149ca2b061df615b34f359667b5
file_sha256|src/muhtari_adapter.c|f77030804eeaa31958ac767f554f8c9a7331458213dfcf169fe24f415d61eed7
file_sha256|src/nesturbator_adapter.c|aa8accf0825436be2be4a5c3471b7d26be8475db2bf52fd9ea800b0034665ac5
file_sha256|src/synthetic.c|8d694267b40abb0ffa7835808a1a217078125157937603aa88185e2cae5e2797
<!-- fit-binding:end -->

## Input timing

**Measured Gamebloke behavior.** The clean guest run applied ordered events at
cycles 0, 1,024, and 2,048 and reported final mask 2. Moving the A event from
1,024 to 1,536 changed case 21001 from `pass` to `fail`, while the final mask
and number of applied events stayed the same. This distinguishes guest-visible
input timing from the final button state. [Measurement: `proof.json#/input` and
`proof.json#/refusal_proof/timing_control`; Gamebloke contract:
`docs/core-api-v1.md:86-96`]

**Inspected LibFuturo contract.** `lf_set_input` accepts one pending logical
button mask. The shared public enum declares `LF_INPUT_AT_ADVANCE_START`; the
selected profile defines its sampling point. The inspected Muhtari contract
samples later input at the next positive advance start at VBlank, and
`lf_set_input` itself performs no guest work. [Source:
`include/libfuturo/libfuturo.h:60-93,322`;
`docs/contract.md:80-88`;
`docs/muhtari-profile.md:103-110`]

**Fit.** Both APIs separate logical input from physical device mapping. The
current LibFuturo request surface has no copied master-cycle event list or
ordered intra-advance event schedule equivalent to Gamebloke's. Calling
`lf_set_input` between frame advances cannot reproduce the measured cycle-1,536
control inside a single frame advance. This is an interface gap inferred from
the inspected declarations and sampling rules; it is not a claim about every
possible LibFuturo core implementation.

**Follow-up.** Before considering an adapter, a GBA-specific profile must
declare how it accepts ordered master-cycle input events. A second relocated
consumer must run the same diagnostic and prove the pass/fail timing control at
the same guest cycles, including equal-cycle ordering and pending-event
postconditions.

## Bounded work

**Measured Gamebloke behavior.** The clean request asked for 200,000 core units
under a 300,000-cycle ceiling and reached a guest terminal at cycle 197,285.
With a positive 2,048-cycle ceiling, a 128-unit probe completed at cycle 1,214
and emitted two audio frames. The larger request returned `work_exhausted` with
zero committed cycles, unchanged state/output, and a full retry equivalent to
the clean run. [Measurement:
`proof.json#/execution` and `proof.json#/refusal_proof/bounded_probe`;
Gamebloke contract: `docs/core-api-v1.md:98-118`]

**Inspected LibFuturo contract.** `lf_run_request.work_units` and each
`lf_profile`'s unit bounds define guest work; the shared contract requires
preflight work/capacity refusals to avoid guest progress and caller writes. The
unit may be a frame or profile-specific step. The Gabbaboy profile describes
instruction-boundary consumption and a nominal frame interval, while the
Nesturbator profile reports optional cumulative source ticks separately and
allows instruction-boundary completion beyond its nominal tick target.
[Source: `include/libfuturo/libfuturo.h:24-45,127-155,169-204`;
`docs/contract.md:91-120`;
`docs/gabbaboy-profile.md:96-105,151-180`;
`docs/nesturbator-profile.md:114-147`]

**Fit.** The shared profile-unit maximum and preflight refusal model are useful
bounded-work abstractions. The request has no per-call master-cycle ceiling,
however, and frame completion or optional source-clock reporting is not a
cycle-budget refusal contract. It therefore cannot directly preserve
Gamebloke's 2,048-cycle bound or staged exhaustion semantics. The exact work
unit, first partial interval, overshoot, and optional source-clock behavior
remain profile-specific.

**Follow-up.** A candidate GBA profile must expose a strict guest-cycle limit or
a core stepping primitive that can enforce one, with measured requested and
actual cycles. Its positive-budget exhaustion test must show no published
progress/output and compare a later valid retry with an untouched reference.

## Output ownership

**Measured Gamebloke behavior.** The caller supplies a byte buffer for 1,540
bytes of stereo S16LE audio and later asks `gbl_v1_read_video` for one complete
76,800-byte BGR555LE frame. One-byte-short audio and video requests returned
`insufficient_capacity`, preserved every public observation and caller byte,
and succeeded when retried with the correct extent. [Measurement:
`proof.json#/audio`, `proof.json#/video`, and the `audio-capacity` and
`video-capacity` entries in `proof.json#/refusal_proof/cases`;
Gamebloke contract: `docs/core-api-v1.md:137-160`]

**Inspected LibFuturo contract.** `lf_run_request` contains caller-owned video
and `int16_t` audio spans; results report scalar channel-value counts, not
sample frames. `LF_AUDIO_S16_NATIVE` is native-endian, while pixel format and
extent are selected by profile. The shared contract requires disjoint output
spans and says overlap detection is not promised; preflight capacity failures
must not advance or write. The inspected real profiles use INDEX8 or RGB24
video, and their audio formats/counts are profile-defined. [Source:
`include/libfuturo/libfuturo.h:48-52,111-155`;
`docs/contract.md:39-68,115-133`;
`docs/muhtari-profile.md:103-117`;
`docs/gabbaboy-profile.md:96-122`;
`docs/nesturbator-profile.md:114-136`]

**Refusal boundary.** Preflight short-capacity refusals preserve guest
continuation and caller media spans. A GabbaBoy native output-full stop can
also map to `LF_BUFFER_TOO_SMALL` after native execution has started. The
unpublished output and zero completed public work units do not prove zero
native progress or rollback. Callers must use the selected profile's
postcondition instead of inferring atomicity from the status alone. [Source:
`docs/contract.md:125-133`;
`src/gabbaboy_adapter.c:1676-1684,1740-1804`;
`docs/gabbaboy-profile.md:190-205`]

**Fit.** Both designs keep output storage with the host and can preserve tails
when the profile succeeds. The data boundary differs: Gamebloke returns
explicit little-endian bytes and provides a separate complete-frame read;
LibFuturo reports host-native `int16_t` samples through the advance request and
uses per-profile pixel formats. A future adapter would need explicit channel
count, byte-order, and pixel-format conversion. It must not assume the sample
counts or frame extents from another profile.

**Follow-up.** A second consumer must compare every produced byte and tail
canary for the selected GBA profile, prove disjoint request/result/media spans,
and exercise short output capacities before and after a valid retry. The target
profile must state the exact output encodings and refusal postconditions.

## Evidence semantics

**Measured Gamebloke behavior.** The receipt records profile `agb` v16, no BIOS,
ROM-only content, guest case 21001 `pass`, terminal reason `no_bios_swi`, raw
format/limit observations, literal A/V values, and a separate guest `FAIL`
timing control. API status, guest verdict, terminal outcome, and hardware
qualification remain distinct; qualification is `unknown`. Replay hashes match
fresh outputs, while literals and guest mailbox assertions provide the semantic
checks. [Measurement: `proof.json#/profile`, `proof.json#/guest`,
`proof.json#/execution`, `proof.json#/video`, `proof.json#/audio`, and
`proof.json#/refusal_proof/timing_control`;
Gamebloke contract: `docs/core-api-v1.md:10-14,120-143`]

**Inspected LibFuturo contract.** `lf_run_result` separates actual/cumulative
work, sampled buttons, video/audio validity, stop reason, formats, and optional
source-clock validity. The shared contract calls LibFuturo's C contract
experimental; it does not promise a stable binary ABI. Its synthetic, Muhtari,
GabbaBoy, and Nesturbator profile documents contain profile-specific examples
and evidence. The inspected source profile dispatch declares no GBA/AGB
profile. [Source: `include/libfuturo/libfuturo.h:127-155,169-213`;
`docs/contract.md:1-18,91-133`;
`src/synthetic.c:20-50,311-343`;
`docs/synthetic-profile.md:1-12`;
`docs/muhtari-profile.md:1-17`;
`docs/gabbaboy-profile.md:1-16`;
`docs/nesturbator-profile.md:1-18`]

**Fit.** LibFuturo's separate progress, validity, format, and stop fields align
with Gamebloke's separation of API status from guest results. Its profile
examples establish behavior only for their declared cores and machines. The
current checkout does not establish a GBA route, a stable binary ABI, a
distribution path, or Playstead support. The inspected source state cannot be
used to make those claims.

**Follow-up.** A future decision needs a GBA profile bound to an exact core,
BIOS mode, cartridge and build; a mailbox-style guest semantic control with a
wrong-input failure; literal media evidence and replay identity; and an explicit
qualification/model-limit statement. ABI stability, dependency licensing,
distribution, and any Playstead adapter require separate evidence and owner
decisions.

## Recommendation

Keep the current Gamebloke v1 API as the only demonstrated GBA consumer route.
LibFuturo offers reusable host-facing concepts for profile-defined work,
caller-owned outputs, and structured validity, but the inspected declarations do
not express Gamebloke's intra-advance master-cycle input schedule or strict
guest-cycle ceiling, and the profile registry contains no GBA/AGB profile.
Defer any dependency or contract change until an exact GBA profile and an
isolated installed-consumer proof demonstrate input timing, bounded work,
rollback/retry, output conversion, and independent guest evidence end to end.

The checker binds this report's structure, proof digest, fixture/source
identity, and LibFuturo source fingerprints. It does not automate the fit
judgment or authorize adoption.
