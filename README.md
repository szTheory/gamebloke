# Gamebloke

An experimental, from-scratch Game Boy Advance emulator with a Libretro core.
This is the first public prerelease: the core is functional for local,
BIOS-free `.gba` content, but it is not yet a compatibility or accuracy claim.

- **Core:** `gamebloke_libretro.so` (Linux x86_64), with `gamebloke_libretro.info`
- **Release line:** `v0.3.0-alpha.1`
- **License:** Apache-2.0 (see `LICENSE`)

## Install (Steam Deck / ES-DE / RetroArch)

1. Download the release assets and verify them:

   ```sh
   sha256sum -c SHA256SUMS
   ```

2. Copy both files into the RetroArch cores directory used by your frontend.
   On a Steam Deck with the Flatpak RetroArch:

   ```sh
   mkdir -p ~/.var/app/org.libretro.RetroArch/config/retroarch/cores
   cp gamebloke_libretro.so gamebloke_libretro.info \
     ~/.var/app/org.libretro.RetroArch/config/retroarch/cores/
   ```

3. In ES-DE, choose RetroArch as the emulator for the GBA system and select the
   **Gamebloke** core; or launch RetroArch directly and load the core.

4. The core option `gamebloke_hle` defaults to `agb-hle`, the experimental
   high-level BIOS-service path; select `none` for the byte-identical mask-0,
   BIOS-free direct-start path. Restart content after changing it.

## Known limitations

- No Nintendo BIOS is included or required; the core runs BIOS-free content.
- Libretro checkpoints for `agb-hle` at frame boundaries with the same core
  build and exact cartridge. The frontend owns checkpoint files.
- Cartridge save and backup media are unsupported.
- The `agb-hle` path implements a bounded, specification-based service batch
  (`CpuSet`, `CpuFastSet`, `Halt`, `IntrWait`, `VBlankIntrWait`, an IRQ
  trampoline, `Div`, and `Sqrt`). It is experimental and not BIOS-equivalent.
- Performance is characterization-only. On the patched homebrew Arkanoid
  fixture the measured rate is roughly 20–24 guest FPS against a 59.7275 Hz
  derived cadence; there is no speed target or regression bar.
- No compatibility, accuracy, playability, real-time, or presentation claim is
  made. Steam Deck and ES-DE are not yet qualified; the automated evidence is a
  headless Libretro session plus owned synthetic fixtures.
- Use only content you are legally entitled to use. No ROMs, BIOS bytes, saves,
  or commercial content are included in this repository or its releases.

## Feedback

When reporting what works or breaks, include the game title, region/revision,
the core option (`none` or `agb-hle`), the host/frontend, and the first visible
failure or stop. A fresh valid frame and a guest-visible input response are
different observations from presentation or playability; report them separately.

## Releasing

Releases are cut from tags. See `docs/releasing.md`.
