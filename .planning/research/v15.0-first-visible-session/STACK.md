# Stack Research — v15.0 First Visible Session

**Project:** Gamebloke
**Researched:** 2026-12-09
**Scope:** Stack additions and changes for the four NEW v15.0 capabilities:
(a) a thin libfuturo adapter prototype (BGR555 to RGB24, validated against
archived Phase 21 proof bytes), (b) a real RetroArch session with a valid frame
and input response, (c) a jsmolka external-oracle local lane with pass counts,
and (d) a post-fix performance re-profile. The HLE batch itself is C17 core work
and adds no library; it appears only where it changes an integration point.
**Overall confidence:** HIGH for repository and locally inspected tool facts;
MEDIUM for upstream versions and the optional automated RetroArch lane; LOW for
any hardware, compatibility, playability, or real-time claim.

## Bottom Line

- **No new runtime dependency for the canonical core, runner, Libretro module,
  or public API.** All four capabilities reuse existing binaries and tools.
- **All four new lanes stay local/owner; none enters public CI.** The only
  optional new host tools are Xvfb, xdotool, and Mesa llvmpipe inside a pinned
  Linux container for automated RetroArch input response.
- **Restore the missing Phase 21 archive before the libfuturo validation.**
  `sh scripts/check-installed-consumer.sh --archive-preflight` currently fails
  because `.planning/milestones/v5.0-phases/` is absent from `main`. The archive
  exists on branch `gsd/v4.0-audio` (commit `a72dd49c`).
- **The libfuturo prototype targets `LF_VIDEO_RGB24`, which libfuturo already
  supports.** It does not need a 16-bit video extension, a libfuturo GBA
  profile, a library link, or a vendored header.
- **jsmolka pass counts must be derived from a source-bound count table, not
  from the failure number alone.** At the pinned revision, the first-stop
  numbers are 234 (ARM) and 227 (Thumb), but only 91 and 102 test labels
  respectively precede those stops. Memory passes 13/13. Report this as
  "passed before a named profile stop," never as a clean full-suite pass.
- **The performance re-profile reuses `phase41_measure.py` and
  `phase43_profile.py` with macOS `sample(1)`.** No benchmark library and no
  speed gate.

## Lane Boundary

| Lane | Public CI | Local/owner |
|---|---:|---:|
| Canonical core, runner, public API, owned synthetic fixtures | yes | yes |
| Hermetic Libretro consumer / callback-boundary checks | yes | yes |
| Real RetroArch session (frame + input response) | no | yes |
| jsmolka ARM/Thumb/memory suites | no (Nintendo logo bytes) | yes |
| libfuturo adapter prototype | no | yes |
| Post-fix performance re-profile | no (private fixture) | yes |

## Recommended Stack

### Core Technologies (Unchanged)

| Technology | Version | Purpose | Why |
|---|---|---|---|
| C17 / CMake / Ninja | Existing: C17, CMake 3.25 floor, Ninja | Core, runner, adapters, public API | All four lanes consume the existing build; no language or build-system change. |
| Gamebloke public API v1 (`gamebloke::api`) | Repo HEAD | Host boundary for the libfuturo prototype | Installed, opaque, caller-owned buffers; `gbl_v1_read_video` returns one complete 76,800-byte BGR555LE frame. |
| Libretro API header and module | API version 1, repo HEAD | RetroArch session | Existing module; requires XRGB8888; `.gba` content; saves and savestates declared false. |
| `agb-hle` profile and closed registry | v14.0 (`cpuset`); v15.0 batch extends it | Enables the Golden Sun route past `no-bios-irq` | No new library. The Libretro adapter needs a runtime core option to install the HLE mask, per `ARCHITECTURE.md`. |

### New Capability Lanes

| Capability | Technology / Version | Purpose | Integration Point | Lane |
|---|---|---|---|---|
| (a) libfuturo adapter prototype | C17; libfuturo public header at commit `3ff0daeef9fb5cb3610649dc8b07a9393e1a8c02` as a read-only reference (Apache-2.0); Python 3.8+ standard library or a C test | Convert BGR555LE 240x160 to RGB24 240x160 (stride 720, extent 115,200 bytes); validate against Phase 21 proof values | Local CMake project under `examples/libfuturo-adapter/` (or `adapters/libfuturo/`) linking `gamebloke::api`; `gbl_v1_read_video`; same `expand5 = (c << 3) \| (c >> 2)` as the Libretro adapter | Local only |
| (b) real RetroArch session | RetroArch **1.22.2** stable (released 2025-11-20; installed macOS app is 1.22.2) + existing `gamebloke_libretro` module | Valid frame and input response; owner-visible session | `GBL_LANE=local-libretro`; `scripts/play-playable0-local.sh --smoke`; `--max-frames=120 --max-frames-ss --max-frames-ss-path=...`; recommended `gamebloke_hle` core option for Golden Sun | Local/owner; optional pinned Linux container |
| (b, automated input proof) | Xvfb + xdotool + Mesa llvmpipe in a pinned Ubuntu 26.04 container; Python 3 standard library `zlib` for PNG decode | Hold Right, capture the max-frames screenshot, compare the marker region | RetroArch 1.22.2 under `DISPLAY=:99`; `xdotool keydown Right`; `--max-frames-ss-path`; PNG decode | Local only, not CI |
| (c) jsmolka pass-count lane | Existing `scripts/run-local-cpu-suites.sh`, `tests/gates/jsmolka_case.cmake`, `scripts/derive-local-jsmolka.py`; pinned `a7113b67e63f83a9b321696ddd7042ccfad6c881`; Python 3 standard library | Run ARM/Thumb/memory suites; report passed / stop / unrun counts | Extend the existing gate's JSON output with a source-bound count table; keep the result register semantics | Local only, not CI |
| (d) post-fix performance re-profile | Existing `tests/gates/phase41_measure.py`, `tests/gates/phase43_profile.py`, `tests/gates/phase35_benchmark.py`; macOS `/usr/bin/sample`; Release `diagnostics-arm` | Refresh throughput and hotspot attribution after the v13 fixes | `phase41_measure.py measure`; `phase43_profile.py capture --captures 3`; new dated receipt | Local only, not CI |

### Supporting Libraries and Tools

| Tool | Version | Purpose | When to Use |
|---|---|---|---|
| Python 3 | 3.8+ (already required) | Gate logic, PNG decode via `zlib`, count table | All local lanes; no new package. |
| macOS `sample(1)` | `/usr/bin/sample` (Xcode CLT) | 1 ms exclusive sample attribution | Post-fix re-profile. |
| Linux `perf` | Host version, optional | Cross-check hotspot attribution | Only where the host permits sampling; never a required dependency. |
| `ffmpeg` | 8.0.1 on the local host, optional | Convert PNG/MKV only if the Python decoder is insufficient | Do not make it required; the preferred path is Python standard library. |
| Xvfb / xdotool / Mesa llvmpipe | Ubuntu 26.04 archive packages, pinned by container image digest | Automated RetroArch input and screenshot | Optional local container only; record `dpkg-query -W xvfb xdotool libgl1-mesa-dri`. |

## Capability Detail

### (a) libfuturo Adapter Prototype

**Contract facts.** The current libfuturo checkout is HEAD
`3ff0daeef9fb5cb3610649dc8b07a9393e1a8c02` (2026-12-09), Apache-2.0, and still
experimental. It declares `LF_VIDEO_GRAY8`, `LF_VIDEO_RGB24`, and
`LF_VIDEO_INDEX8`, but no GBA/AGB profile. The Phase 21 fit found no matching
GBA route; adoption, contract changes, and Playstead integration remain separate
owner decisions.

**Target format.** `LF_VIDEO_RGB24`, 240x160, byte order R, G, B, stride 720
bytes, extent 115,200 bytes. This is the existing host conversion, not a new
libfuturo extension. The libfuturo contract requires the caller to supply the
video span and stride; the adapter must write only the complete frame and
preserve any tail.

**Integration point.** Build a thin C shim that:
1. Loads the Phase 21 diagnostic through `gamebloke::api` (`gbl_v1_create`,
   `gbl_v1_load_rom`, `gbl_v1_set_input`, `gbl_v1_advance`).
2. Reads the complete 76,800-byte BGR555LE frame with `gbl_v1_read_video`.
3. Converts each pixel with the same 5-bit expansion used by
   `adapters/libretro/gamebloke_libretro.c`:
   `r = (v & 31)`, `g = ((v >> 5) & 31)`, `b = ((v >> 10) & 31)`, each expanded
   as `(c << 3) | (c >> 2)`.
4. Writes RGB24 in R, G, B order at stride 720 and reports extent 115,200.

Do not introduce a second conversion policy. A shared helper is not needed for
the prototype; the three-line expansion is clearer than a new adapter library.

**Validation against Phase 21 proof values.** Use the archived Phase 21
fixture and record:

| Check | Expected |
|---|---|
| Fixture identity | 1,024 bytes, SHA-256 `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339` |
| Guest terminal | 197,285 cycles, 17,957 retired instructions, 385 stereo audio frames / 1,540 bytes |
| BGR555 frame | 76,800 bytes; row 1 at byte 480 is `1f 00 e0 03 00 00` (pixels 31, 992, 0) |
| RGB24 row 1 | At byte 720: `ff 00 00 00 ff 00 00 00 00` |
| Full RGB24 frame | 115,200 bytes, stride 720 |
| Mid-value vector | BGR555 `0x0010` (red 16) -> RGB24 `84 00 00`; proves the expansion, not only the extremes |

**Archive gap (blocking integration detail).** The v5.0 phase archive is absent
from `main`. The command
`sh scripts/check-installed-consumer.sh --archive-preflight` fails with
"manifest unavailable" for
`.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/fixture-manifest.json`.
The archive exists on branch `gsd/v4.0-audio`; the manifest at that tip has
SHA-256 `ffddc8684634d1f34c3584d38215cce7ddf6268f9aa282eb8057c2d953a24cc7`.
Restore only the `21-installed-consumer-proof-and-libfuturo-fit/` directory
before validation, or bind the prototype test to the tracked literals in
`examples/installed-consumer/consumer.c` and the archived manifest. Do not add
a dependency to solve this.

**What not to add.** No libfuturo dependency, no vendored libfuturo header, no
GBA profile in libfuturo, no filed extension request (owner gate), and no
Playstead integration. The 16-bit video and intra-advance input extension
requests remain drafts; the prototype does not need them because it converts to
RGB24 and can document the input-timing gap separately.

### (b) Real RetroArch Session

**Version.** RetroArch **1.22.2** is the current stable release (2025-11-20);
the installed macOS app reports 1.22.2. The installed binary contains the
bounded CLI options the project already checks for: `--max-frames`,
`--max-frames-ss`, `--max-frames-ss-path`, and `--log-file`. Note that
`--frames` is a netplay option and is not `--max-frames`.

**Existing path.** `GBL_LANE=local-libretro` builds `gamebloke_libretro` and the
Libretro consumer. `scripts/play-playable0-local.sh --smoke` creates an isolated
RetroArch config, launches the installed app with
`--max-frames=120 --max-frames-ss --max-frames-ss-path=<screenshot>`, and
checks the log marker `Gamebloke local BIOS-free .gba content loaded` plus the
screenshot. That is a real RetroArch session, not a headless consumer.

**Frame proof.** The screenshot is a core frame presented by RetroArch; the log
marker names fresh/complete frame delivery. Keep the frame artifact tied to the
project-authored diagnostic for rights-clean machine evidence.

**Input proof.** Run two sessions with the same config: one with no input and
one with Right held. Compare the marker region. The Playable 0 marker is an 8x8
block at (64,80) in BGR555 `0x03E0`; with Right it moves to (128,80). Add these
config values to the isolated config so the screenshot is 240x160 and the
coordinates are stable:

```text
video_scale = "1"
video_fullscreen = "false"
video_windowed_fullscreen = "false"
aspect_ratio_index = "1"
```

On Linux, run RetroArch under Xvfb and use `xdotool keydown Right`; this is the
pattern RetroArch's own CI uses. On macOS, `osascript`/System Events can inject
keys but requires Accessibility permission (owner gate). The current managed Mac
denies LaunchServices; do not retry or bypass that policy. Use a permitted host
or the Linux container.

**Golden Sun.** The owner-visible session may use the owner-authorized local
Golden Sun file after the HLE batch. The automated screenshot lane should use
the project diagnostic so no commercial content enters an artifact. The
Libretro adapter change recommended in `ARCHITECTURE.md` is a runtime core
option (`gamebloke_hle`, default `none`, value `agb-hle`) plus
`core_options = "true"` in `gamebloke_libretro.info`. That is a metadata and
adapter change, not a new dependency.

**What not to add.** No RetroArch in public CI, no core registration or
buildbot submission, no save or BIOS access, no commercial ROM in artifacts, no
image library, no required ffmpeg, and no second module build.

### (c) jsmolka External-Oracle Local Lane with Pass Counts

**Existing path.** `scripts/run-local-cpu-suites.sh` fetches the pinned ROMs into
ignored `.fixtures/jsmolka/`, derives direct-start variants with
`scripts/derive-local-jsmolka.py`, and runs `tests/gates/jsmolka_case.cmake`.
It refuses hosted CI. The pinned revision is
`a7113b67e63f83a9b321696ddd7042ccfad6c881`; the source is MIT, but the ROMs
carry Nintendo logo bytes and remain local-only.

**Pass-count model.** The suite writes the first failing test number to R12
(ARM and memory) or R7 (Thumb), or zero when all tests pass. The lane should
report:

- `total_tests` from a source-bound count table (test labels in the pinned
  source, bound to the revision and recorded in the manifest or notice);
- `passed_before_stop` = number of test labels whose number is below the
  observed stop;
- `stop_test` and `unrun_after_stop`;
- `all_passed` when the result register is zero.

**Derived at the pinned revision (compute in the lane; do not hard-code):**

| Suite | Test labels | Current outcome | Passed before the stop |
|---|---:|---|---:|
| ARM | 183 | Named profile stop at test 234 (`CMP` with Rd=PC, `0xE15FF000`) | 91 |
| Thumb | 109 | Named profile stop at test 227 (empty `LDM`, `0xC800`) | 102 |
| Memory | 13 | All tests pass (result register zero) | 13 |

These stops are deliberate profile-policy stops, not suite failures. Do not
skip tests, edit upstream test bodies, or count a stop as PASS. Report the
counts alongside the named stop.

**HLE interaction.** None of these suites needs the new HLE services. The pass
counts should be unchanged by the HLE batch; a change is a regression signal to
investigate, not a reason to alter the policy.

**What not to add.** No devkitARM, no mGBA suite, no new test framework, no CI
lane, and no relaxation of the UNPREDICTABLE policy to obtain a clean pass.

### (d) Post-Fix Performance Re-Profile

**Existing path.** `tests/gates/phase41_measure.py` measures the in-game
workload headlessly with matched ABBA pairs; `tests/gates/phase43_profile.py
capture --captures 3` samples the Release driver with macOS `sample(1)` at 1 ms.
Both are local-only because the fixture is in ignored `private/`. The v13 fixes
are commits `24870e5` (`_platform_memmove`) and `d633eff` (`__bzero`).

**Re-profile.** Re-run the same in-game workload after the fixes and after any
v15.0 HLE changes. Record a new receipt; refresh the stale 0.10-0.13x numbers;
confirm whether `_platform_memmove` and `__bzero` remain the top leaves or
whether the bottleneck moved. The result remains a dated, one-host
characterization of the exact fixture, build, and profile.

**No speed gate.** No threshold, no pass/fail on elapsed time, and no hosted FPS
gate. If a new harness is needed because the workload changed, extend the
existing harness; do not add a benchmark framework.

**What not to add.** No Google Benchmark, Tracy, gperftools, or new profiler; no
`-pg`, sanitizer, or frame-pointer build for timing; no CI FPS threshold.

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|---|---|---|---|
| RetroArch automation | macOS app for the owner session; Xvfb + xdotool in a pinned Linux container for machine proof | `miniretro` or a headless libretro frontend | Not a real RetroArch session; the existing Libretro consumer already covers the core boundary. |
| Input injection | Xvfb + xdotool | macOS `osascript` / System Events | Requires Accessibility permission; the managed host denies launch. Use only on a permitted owner host. |
| Screenshot comparison | Python standard library `zlib` PNG decode | ImageMagick, OpenCV, libpng, required ffmpeg | Adds a dependency for a small, bounded check. ffmpeg stays optional and local. |
| libfuturo integration | Header-reference-only shim, RGB24 | Link libfuturo or add a GBA profile | No GBA profile; the library is experimental and Apache-2.0; a link adds no value for the proof. |
| jsmolka reporting | Extend the existing CMake gate | New test framework or parser | The gate already runs the suites and validates results; only count reporting is new. |
| Performance tooling | Existing phase41/43 harnesses + `sample(1)` | New benchmark library or hosted FPS gate | The workload is a full emulator frame, not a microbenchmark; no speed gate exists. |

## What NOT to Use

| Avoid | Why | Use Instead |
|---|---|---|
| libfuturo as a core dependency, vendored header, or new GBA profile | No GBA profile; experimental Apache-2.0 contract; adoption is an owner decision | Header-reference-only local prototype; RGB24 conversion |
| Filing libfuturo 16-bit video or intra-advance input extension requests | External publication is an owner gate; the prototype does not need them | Draft only; use RGB24 and document the input-timing gap |
| Playstead integration | Separate owner decision; the current Playstead route is managed mGBA | Defer |
| RetroArch in public CI | Managed host launch denial; commercial/local content; heavy dependency | Local/owner lane; keep hermetic Libretro consumer tests in CI |
| Commercial ROMs, BIOS bytes, saves, or logo-bearing test ROMs in CI | Rights boundary | Owned synthetic diagnostics; jsmolka local-only |
| ImageMagick, OpenCV, libpng, or a required ffmpeg | Dependency for a small screenshot check | Python standard library `zlib`; optional local ffmpeg |
| Google Benchmark, Tracy, gperftools, `-pg`, sanitizers for timing | Changes code generation; no speed gate | Existing phase41/43 harnesses + Release `sample(1)` |
| A second Libretro module or core variant for HLE | Violates one canonical machine | One module + `gamebloke_hle` core option |
| devkitARM / mGBA suite / a new test framework for jsmolka | Not needed; adds toolchain and rights cost | Existing pinned jsmolka lane |
| Bypassing the macOS LaunchServices denial | Host policy; not authorized | Use a permitted host or the Linux container |

## Stack Patterns by Variant

**If the owner has a permitted macOS host:**
- Use RetroArch 1.22.2 and `scripts/play-playable0-local.sh --smoke` for the
  visible session.
- Press Right manually for the input response; retain the screenshot and log.
- Use the `agb-hle` core option for Golden Sun and the project diagnostic for
  rights-clean machine artifacts.

**If no permitted macOS host is available:**
- Use a pinned Ubuntu 26.04 container with RetroArch 1.22.2, Xvfb, xdotool, and
  Mesa llvmpipe.
- Run two sessions (no input / Right held) and compare the marker region.
- Keep it local-only; do not add it to public CI.

**If the libfuturo prototype is committed:**
- Keep the libfuturo header external (`-I` from `~/projects/libfuturo`); do not
  vendor it.
- Record the Apache-2.0 notice and the exact commit; do not install or ship it.
- Keep the prototype out of the installed package and CI.

**If the HLE batch changes the Golden Sun route:**
- Re-run the local replay and the RetroArch session; record the next stop and
  frame validity separately.
- Do not claim presentation or playability from a valid frame alone.

## Version Compatibility

| Item | Constraint / Note |
|---|---|
| RetroArch | 1.22.2 stable (2025-11-20); local app 1.22.2; `--max-frames`, `--max-frames-ss`, `--max-frames-ss-path` verified in the installed binary. `--frames` is netplay, not `--max-frames`. |
| Libretro API | API version 1; core requires XRGB8888; module `.dylib`/`.so`; `.info` declares `.gba`, saves false, savestate false. |
| Gamebloke API v1 | 240x160, 76,800-byte BGR555LE; `gbl_v1_read_video`; no BIOS, save, or presentation backend. |
| CMake / C17 / Ninja | 3.25 floor, C17, extensions off; unchanged. |
| Python | 3.8+ standard library; no new package. |
| libfuturo | HEAD `3ff0daeef9fb5cb3610649dc8b07a9393e1a8c02` (2026-12-09), Apache-2.0, experimental; `LF_VIDEO_RGB24`; no GBA profile. Re-read before any adoption. |
| jsmolka | Pinned `a7113b67e63f83a9b321696ddd7042ccfad6c881`, MIT; logo bytes local-only; BIOS test not fetched. |
| Phase 21 archive | Absent from `main`; restore from `gsd/v4.0-audio` (commit `a72dd49c`; manifest SHA-256 `ffddc86...`) or use the tracked literals. |
| macOS `sample` | `/usr/bin/sample`; Xcode CLT; local-only. |
| Xvfb / xdotool / Mesa | Ubuntu 26.04 archive versions; pin by container image digest and record `dpkg-query -W`. |

## Sources

- **Repository, read directly (HIGH):** `.planning/PROJECT.md`,
  `.planning/ROADMAP.md`, `AGENTS.md`,
  `.planning/workstreams/bios-less-service-path/ROADMAP.md` and `STATE.md`,
  `docs/verification.md`, `docs/retroarch-first-use.md`, `docs/core-api-v1.md`,
  `docs/jsmolka-source-audit.md`, `adapters/libretro/gamebloke_libretro.c`,
  `adapters/libretro/gamebloke_libretro.info`, `profiles/agb.json`,
  `profiles/agb-hle.json`, `contracts/hle-services.json`,
  `include/gamebloke/gamebloke_v1.h`, `scripts/play-playable0-local.sh`,
  `scripts/run-local-cpu-suites.sh`, `scripts/check-installed-consumer.sh`,
  `tests/gates/jsmolka_case.cmake`, `tests/gates/phase41_measure.py`,
  `tests/gates/phase43_profile.py`, `tests/fixtures/manifest.json`,
  `tests/fixtures/jsmolka-NOTICE.md`, `examples/installed-consumer/consumer.c`.
- **Archived Phase 21 record (HIGH for archived content, but not on `main`):**
  `git show a72dd49c:.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/{fixture-manifest.json,21-VERIFICATION.md,LIBFUTURO-FIT.md}`;
  the archive tip on `gsd/v4.0-audio` has manifest SHA-256
  `ffddc8684634d1f34c3584d38215cce7ddf6268f9aa282eb8057c2d953a24cc7`.
- **libfuturo (HIGH for read facts):** `include/libfuturo/libfuturo.h`,
  `docs/contract.md`, `docs/nesturbator-profile.md`,
  `docs/gabbaboy-profile.md` at HEAD
  `3ff0daeef9fb5cb3610649dc8b07a9393e1a8c02`; Apache-2.0.
- **jsmolka pinned source (HIGH for source facts; counts derived):**
  `arm/*.asm`, `thumb/*.asm`, `memory/*.asm`, `lib/macros.inc` at
  `a7113b67e63f83a9b321696ddd7042ccfad6c881`; README.
- **RetroArch (MEDIUM-HIGH):** local app 1.22.2 and its `--help` strings;
  [RetroArch 1.22.2](https://www.retroarch.com/);
  [Libretro CLI guide](https://docs.libretro.com/guides/cli-intro/);
  [RetroArch source and man page](https://github.com/libretro/RetroArch);
  [RetroArch CI Xvfb + xdotool workflow](https://github.com/libretro/RetroArch/tree/master/.github/workflows).
- **Web search results (MEDIUM):** RetroArch 1.22.2 stable release and
  `--max-frames` semantics; Xvfb + xdotool CI pattern. Publication dates
  checked; no year was injected into search queries.

---

*Stack research for: Gamebloke v15.0 First Visible Session*
*Researched: 2026-12-09*
