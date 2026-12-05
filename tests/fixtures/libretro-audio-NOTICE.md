# Gamebloke Libretro Audio Diagnostic Notice

`libretro-audio-diagnostic-<source-sha256>.gba` is generated at test time from
the original Gamebloke source `tests/fixtures/libretro_audio_diagnostic.c`. The
full source digest in the filename makes each source revision select a new
build output. The guest starts directly without BIOS bytes, displays a small
input-controlled marker, and enables one square-wave channel routed to the left
software-mixer output. It contains no logo, artwork, commercial content, BIOS,
save data, or third-party fixture bytes.

The owner authorized this project-authored diagnostic for local Phase 24.1
verification. Its permitted use is **local-only**. It must not be used in public
CI, uploaded, packaged, or redistributed. The project-wide license and general
redistribution status remain owner-pending. The source and generated-image
digests identify exact bytes and do not grant rights beyond this local-use
authorization.

The generated image is written below the ignored build directory and should
not appear in Git status or task logs. Evidence from the fixture describes
Gamebloke's selected software model and Libretro delivery only; it is not
hardware qualification or commercial-game compatibility evidence.

## Fixture authority

```text
fixture_id=libretro-audio-diagnostic
permitted_use=local-only
permitted_environment=local-libretro-phase24.1
license_status=owner-authorized-local-use; redistribution-not-authorized
public_ci=false
upload=false
package=false
redistribution=false
bios=none
profile=agb
cartridge=rom-only
```
