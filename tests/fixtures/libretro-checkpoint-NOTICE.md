# Gamebloke Libretro checkpoint fixtures

`owned-hle-checkpoint.gba` is a 2,048-byte original Gamebloke diagnostic
generated from [instruction_image.c](instruction_image.c). The fixture
revision is the generator source with SHA-256
`4db2e901bf81cd4d5b156676ec5f6fab88213ef1beadc833ec10795206d28f0f`.
It extends the existing owned HLE input diagnostic with a repeating square
wave on both audio channels.

Build the host C17 generator with the CI preset and the
`gbl_owned_instruction_images` target. It emits the fixture under
`build/ci/generated/fixtures`. The expected image SHA-256 is
`2ddc9e7af66411b117f17c8b51497f8c6972211863c9ab06bbd16316f169e5bd`.

The same recipe emits the existing `owned-hle-frame-stop.gba` used to
check video delivery after a terminal guest stop. Its expected SHA-256
is `05e3802f13eb70f82636abd7ce8dc2646d750bd8fb7ad8471b95e9121bd076d7`.

The fixtures use the repository's [Apache-2.0 license](../../LICENSE) and
the approved original-fixture scope for local and public CI verification.
They require an `agb-hle` Libretro module and the scripted dynamic consumer.
They contain original instructions and data and require no BIOS file,
commercial content or cartridge save files. CI generates them from source.
