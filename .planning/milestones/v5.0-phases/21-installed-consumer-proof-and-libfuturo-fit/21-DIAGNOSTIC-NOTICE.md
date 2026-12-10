# Phase 21 diagnostic use notice

`phase21-diagnostic.gba` is generated from the original C17 source
`tests/fixtures/phase21_diagnostic.c` at Git revision
`df81ca48fccb276f828d1cf70d6acbaa88d82b27`. The source SHA-256 is
`1b489e35ef9f62cc8ad82470f67b28f172d29c091763b827ca8f1adeb17d9b25`; the
generated image SHA-256 is
`761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`.
The image is a 1024-byte direct-start, ROM-only diagnostic with no BIOS bytes,
commercial game content, or borrowed fixture data.

The owner authorized this one original diagnostic for local Phase 21
verification only. No public license is asserted, and redistribution rights
remain unknown. The authorization does not permit public CI, upload,
redistribution, packaging, publication, or use outside Phase 21. Do not infer
additional rights from authorship, a matching digest, or a successful run.

The local script generates the image at the ignored path
`build/phase21-local/fixture/phase21-diagnostic.gba`. It builds the C17 source
with the recorded host compiler and flags in `fixture-manifest.json`. The
consumer exercises the `agb` profile, profile version 16, direct start,
ROM-only cartridge, and no-BIOS mode. Its expected guest case is 21001; the
normal timestamped A/B sequence passes, while moving A to cycle 1536 produces
the expected guest FAIL case.

The proof separately asserts BGR555 little-endian pixels and pre-PWM signed
16-bit little-endian audio. The hardware qualification remains UNKNOWN. These
local results establish the selected software-model path and reproducibility;
they do not establish physical hardware accuracy, broad game compatibility, or
permission to distribute the image.
