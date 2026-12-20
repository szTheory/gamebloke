# Gamebloke {{TAG}} — experimental GBA Libretro core (Linux x86_64)

**Source revision:** {{REVISION}}

Prerelease of Gamebloke's GBA Libretro core. This is an experimental,
from-scratch emulator, not a compatibility or accuracy claim.

## Assets

- `gamebloke_libretro.so` — Linux x86_64 Libretro core
- `gamebloke_libretro.info` — matching core metadata
- `rkanoid-fast-smoke.gba` — pinned MIT Arkanoid homebrew smoke test
- `rkanoid-fast-smoke-NOTICE.md` and `rkanoid-fast-smoke-LICENSE.txt`
- `SHA256SUMS` — verify with `sha256sum -c SHA256SUMS`
- `BUILD-INFO.txt` — release version and source revision

## Known-good smoke test

Load `rkanoid-fast-smoke.gba` with the default `gamebloke_hle=agb-hle`.
Expected: the title screen appears within a few seconds; Start begins
the game; Left/Right moves the paddle; sound is produced, and may be
choppy when the host runs below full speed. This is MIT-licensed
homebrew source built from its pinned recipe, not a commercial ROM.

## Install (Steam Deck / ES-DE / RetroArch)

1. Verify the assets with `sha256sum -c SHA256SUMS`.
2. Copy `gamebloke_libretro.so` and `gamebloke_libretro.info` into the
   RetroArch cores directory used by your frontend. On a Steam Deck
   with the Flatpak RetroArch:
   `~/.var/app/org.libretro.RetroArch/config/retroarch/cores/`
3. In ES-DE, select RetroArch as the GBA emulator and choose the
   Gamebloke core; or load the core directly in RetroArch.
4. The core option `gamebloke_hle` defaults to `agb-hle`, the
   experimental HLE path; select `none` for the byte-identical
   mask-0, BIOS-free path. Restart content after changing it.

## Known limitations

- No Nintendo BIOS is included or required; BIOS-free content only.
- No cartridge saves.
- Save states work only for an `agb-hle` session with the exact same
  core build and cartridge; states from another build are refused.
- Save states are qualified on Steam Deck only by the Phase 68
  checkpoint rehearsal: one scene, one setup, and one build. Its
  results were recovered from retained evidence after an outer
  watchdog cut the run short, so the installed-checksum match and
  state isolation are inferred, not observed.
- `agb-hle` is experimental: a bounded specification-based service
  batch (CpuSet, CpuFastSet, Halt, IntrWait, VBlankIntrWait, IRQ
  trampoline, Div, Sqrt), not BIOS-equivalent.
- The v19.0 speed target is at least 59.73 guest frames per second on
  the scripted-play bundled fixture with no reported audio underrun,
  checked on a Steam Deck in Phase 72. Deterministic guest-instruction
  counts gate regressions; wall time is reported and never gates.
- No compatibility, accuracy, playability, real-time, or presentation
  claim. Steam Deck qualification is scoped to the Phase 68
  checkpoint rehearsal for one scene, one setup, and one build, with
  results recovered from retained evidence; installed-checksum match
  and state isolation are inferred, not observed. The v19.0 finish
  line is not yet met, commercial titles remain unqualified, and
  subjective playability stays a human judgment.
- Use only content you are legally entitled to use. No ROMs, BIOS
  bytes, saves, or commercial content are included.

## Re-running a release

Re-running the workflow for an existing tag replaces the release
assets. A rebuilt core is a different checkpoint identity and refuses
states made by the earlier asset under the same version. Use a new
alpha tag for a fix; do not reuse a published tag.

## License

Apache-2.0. See the repository `LICENSE`.

## Feedback

Report a game title or an alias, region/revision if you wish, core
option (`none` or `agb-hle`), host/frontend, and the first visible
failure. The core logs a first-stop line with the stop name, CPU
mode, PC, instruction, and exception/fault address, and the exception
line names the SWI service number when the instruction is readable;
paste both lines from the RetroArch log. Do not attach ROMs, BIOS files, saves, or
logs containing personal paths. Keep fresh-frame, input-response,
presentation, and playability observations separate.
