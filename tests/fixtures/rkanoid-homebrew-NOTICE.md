# @rkanoid fast-start homebrew smoke fixture

## Source and license

This raw GBA image is built from the maintained `@rkanoid/current-modern`
source tree in [`benoror/gbadev`](https://github.com/benoror/gbadev), pinned to
commit `b61cb1e8d6646789c833522a7d3d64adda27581a`. The repository licenses its
modern rebuild under MIT and excludes its archival Dreamsoft ROMs from that
license. This fixture imports only the modern build inputs listed in
[`rkanoid-modern-source.lock`](rkanoid-modern-source.lock). The MIT license text is included in
[`rkanoid-MIT-LICENSE.txt`](rkanoid-MIT-LICENSE.txt).

The lock lists the 84 regular files used by `make check` and the image build,
including the modern assembly's referenced bitmap and palette inputs. It
records each Git blob ID, mode and byte count from the pinned commit's
[`@rkanoid/current-modern` tree](https://api.github.com/repos/benoror/gbadev/git/trees/8fc54fe184e973394384883e1f69dfb143569b84?recursive=1).
The lock excludes prebuilt images, objects, host executables, and the legacy
and source-art directories. Its SHA-256 is
`0a9af9e29254d100338050d0eb5a98c597d004c88e0d7a806a10143dbb5a8403`.

The source-built image is 179 KiB and is expected to have SHA-256
`b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`.
CI builds it with xPack GNU Arm Embedded GCC 15.2.1-1.1 using the
host-specific archive pinned in `toolchain/arm-none-eabi.lock`.
The exact fast-start source patch is
[`rkanoid-fast-boot.patch`](rkanoid-fast-boot.patch), SHA-256
`dab456eb1e2c3e781c183ed5481dc21db53aebc3197abdab208fa9b99a4bc701`.

Rebuild from the pinned repository and host's locked toolchain by applying the
patch in `@rkanoid/current-modern`, then run:

```sh
make clean
make check
make DEVKITARM=<locked-toolchain-root> CPPFLAGS='-I. -DGBL_TEST_FAST_BOOT=1'
```

The upstream `make check` also passed its 117 host-side physics checks and the
level-data consistency check before this fixture was built.

## Test-only route

`GBL_TEST_FAST_BOOT` skips the long splash and fade delays and the startup
`WaitVBlanks` delays. The patch leaves the title menu, game loop, VCOUNT polling,
and input, sprite, physics and audio logic in the source. The route checks the
fixture manifest, both notices, the source lock, the patch bytes, and the
host toolchain before downloading named files from raw paths at the immutable
commit. Each response must match the
locked size and Git blob ID. The importer rejects redirects and does not
request repository archives or Git object packs. It materializes only verified
regular files. The route applies the patch, runs the upstream checks, and
verifies the resulting image digest. The parent
removes the input tree and generated files after the route.

Three fresh headless runs use the `agb` direct-start, BIOS-none, ROM-only
profile with no save device or optional peripherals. All use a fixed Start/A
sequence and a 6,096,200-cycle budget. The route accepts a stop at the budget
or one cycle earlier and compares frames at epoch 21, from sample cycle
5,898,816 through completion cycle 6,095,936. Two cases include the same Right input and
must produce the same valid, non-black raw frame. The control omits Right and
must produce a different valid, non-black frame. There is no independent
title-menu-to-gameplay witness, so the evidence is input-to-video response and
replay for the exact patched image. Original startup timing, audio correctness,
and commercial-game compatibility remain unestablished.

This is a raw build image without a standard cartridge header. Its logo status
is unverified. The headless route also leaves BIOS boot, hardware accuracy,
physical controls and host presentation outside its claim.

Run the existing ARM diagnostics workflow with the pinned toolchain installed:

```sh
cmake --workflow --preset diagnostics-arm
```

The fixture is licensed for public CI and local use under MIT. It is not a
commercial ROM and is not sourced from the upstream repository's archival
ROM directory.
