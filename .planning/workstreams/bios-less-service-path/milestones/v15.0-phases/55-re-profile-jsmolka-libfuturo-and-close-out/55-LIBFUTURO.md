---
schema: gamebloke.phase55-libfuturo/1
phase: 55
status: validated
archive_source: gsd/v4.0-audio
archive_tip: 614d1c1082e59112699e5115d4cd92c2949558a3
libfuturo_head: 73bc051596985eb1532ed2398e24a49bbe1a9be6
conversion: BGR555LE-to-RGB24
stride: 720
extent: 115200
link: none
vendored_header: none
gba_profile: none
extension_request: none
---

# Phase 55 libfuturo prototype record

This is a local-only prototype result. It restores the Phase 21 planning
archive, reads the archived BIOS-free diagnostic through the installed
`GameblokeCoreApi` package, converts one complete BGR555LE frame to RGB24, and
validates the archived literals. It makes no adoption, link, profile, or filing
commitment. The raw diagnostic and receipts stay in ignored local storage; the
restored archive and this record are tracked planning text.

## Measured Gamebloke behavior

The local driver `examples/libfuturo-adapter/main.c` reads the restored
diagnostic with the installed-consumer regular-file and even-length checks,
creates an `agb` direct-start ROM-only machine, copies the archived input
timeline, and asks for 200,000 complete core units under a 300,000-cycle
ceiling. The run reached the archived guest terminal at 197,285 cycles after
17,957 retired instructions.

`gbl_v1_read_video` returned the complete 76,800-byte BGR555LE frame and left
the four caller tail bytes unchanged. Row 1 at source byte 480 is
`1f 00 e0 03 00 00` (pixels 31, 992, and 0), matching the restored manifest.
`gbl_rgb24_from_bgr555` converted the frame with the same `expand5` as the
Libretro adapter, writing red, green, and blue bytes in order at stride 720 and
extent 115,200. RGB24 row 1 at destination byte 720 is
`ff 00 00 00 ff 00 00 00 00`, and the caller tail past 115,200 is unchanged.
The owned mid-value vector `0x0010` maps to `84 00 00`.

The example project configures against an installed package prefix
(`-Dgamebloke_DIR=<prefix>/lib/cmake/gamebloke`) and links the exported
`gamebloke::api` target, not the raw `build/ci` tree. The driver exits 0 and
prints `libfuturo-adapter: pass`.

## Inspected LibFuturo contract

The read-only inspection used the adjacent local checkout at `../libfuturo`,
HEAD `73bc051596985eb1532ed2398e24a49bbe1a9be6`. The public header still
declares `LF_VIDEO_GRAY8 = 1`, `LF_VIDEO_RGB24 = 2`, and `LF_VIDEO_INDEX8 = 3`,
and `lf_set_input` accepts one pending logical button mask with the
`LF_INPUT_AT_ADVANCE_START` sampling point.

The shared contract is explicitly experimental and does not promise a stable
binary ABI. The inspected source profile registry declares synthetic, Muhtari,
GabbaBoy, and Nesturbator profiles; there is no `agb` or GBA profile
declaration.

## Fit

The RGB24 target and the Gamebloke conversion agree on three-byte R/G/B pixel
order. The prototype is therefore a format-fit proof, not a core integration:
it shows that a complete Gamebloke frame converts deterministically to the
libfuturo RGB24 geometry.

The data boundary still differs. Gamebloke returns explicit little-endian
BGR555LE bytes through a separate complete-frame read; libfuturo selects a
per-profile pixel format and reports validity with its own stop semantics. A
future adapter would need explicit format and extent conversion and must not
assume the sample or frame extents of another profile.

## Input timing

**Measured Gamebloke behavior.** Ordered events at cycles 0, 1,024, and 2,048
produce the archived pass; moving the A event from 1,024 to 1,536 changes the
guest case to fail while the final logical mask stays the same. This
distinguishes guest-visible input timing from the final button state.

**Inspected LibFuturo contract.** `lf_set_input` accepts one pending mask and
performs no guest work; the selected profile defines when that mask is sampled.

**Gap.** Calling `lf_set_input` between frame advances cannot reproduce the
measured cycle-1,536 control inside a single advance. The current request
surface has no copied master-cycle event list or ordered intra-advance
schedule equivalent to Gamebloke's. This is an interface gap inferred from the
inspected declarations and sampling rules; it is not a claim about every
possible libfuturo core implementation.

## Follow-up

Before considering an adapter, a GBA-specific profile must declare how it
accepts ordered master-cycle input events, and a second relocated consumer must
replay the same diagnostic and prove the pass/fail timing control at the same
guest cycles. ABI stability, dependency licensing, distribution, and any
Playstead integration require separate evidence and owner decisions.

## No-adoption boundary

This prototype makes no link to libfuturo, no vendored header, no GBA profile,
and no extension-request filing. The public header remains an external
read-only reference. Filing the input-timing extension request stays an owner gate and is
not performed here.

The restored archive is a local planning record validated by
`sh scripts/check-installed-consumer.sh --archive-preflight`, which printed
`phase21-archive: references verified`. No archive content is executed and no
path outside the restored archive is read by the preflight.
