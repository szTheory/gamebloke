# PPU and video verification

## Phase 13 OBJ and composition

Configure the synthetic-only CI tree once, then run the same-build Phase 13
fast path:

```sh
cmake --preset ci
sh scripts/verify-phase13-fast.sh --bin build/ci
```

The helper checks the source root and lane, validates the exact CTest manifest
and Phase 13 fixture graph, then runs these 11 Phase 13-specific selectors:
`ppu.obj.tracer`, `ppu.obj.regular`, `ppu.obj.affine`, `ppu.obj.budget`,
`ppu.obj.boundary`, `ppu.obj.controls`, `ppu.composition`, `ppu.refusal`,
`determinism.phase13`, `determinism.phase13.controls`, and
`phase13.selection.control`. It excludes the already-proven Phase 7–12 fixture
set while running these selectors. The CI profile checks remain registered,
inventoried, and validated in the Phase 13 fixture graph; the inherited Phase
12 closure runs the shared `profile.lint` and `profile.nc.ppu_policy` checks
once, and the helper verifies those names in the closure output. ASan has no
profile selectors. A missing, duplicate, skipped, disabled, foreign-root, or
unrun case fails the helper.

The helper runs read-only selection and ordering checks before any focused
build or inherited closure. Its control test proves a failed semantic selector
does not reach the inherited-closure sentinel and a clean exact run reaches it
once. It builds `bus_test` and `determinism_test` only when either executable
is missing. Stage timings and the exact Phase 13/inherited membership are
printed at the end.

The canonical full local workflow remains:

```sh
cmake --workflow --preset ci
```

The fast helper is early feedback on the current configured tree; it does not
replace the full workflow.

## Phase 11 sampled rows and transactional visibility

Configure the synthetic-only CI tree when `build/ci` is absent or belongs to
another source root, then run the bounded helper:

```sh
cmake --preset ci
sh scripts/verify-phase11-fast.sh --bin build/ci
```

The helper checks the cache's source root before it can build or run tests. It
uses the Phase 10 focused closure on that same tree, verifies the Phase 11
selector and fixture graph, then runs exactly four common cases: `ppu.latch`,
`ppu.registers`, `ppu.refusal`, and `phase11.selection.control`. The CI lane also
runs `profile.lint` and `profile.nc.ppu_policy`; the ASan lane does not add those
profile cases or the CI-only result cases. Missing, foreign, skipped, disabled,
or unrun checks fail the helper.

The canonical full local workflow remains:

```sh
cmake --workflow --preset ci
```

That workflow owns configure, build, the complete lane, and the post-run test
inventory on a passing run. The CI test preset stops scheduling after the first
failure; a red run can therefore omit later tests and the post-run inventory.
Use focused selectors to diagnose and verify a fix, then rerun the canonical
workflow. The fast helper is early feedback on the current configured tree; it
does not replace the workflow.

Phase 11 compares sampled rows against semantic BGR555 pixel expectations at
line-start boundaries, including writes immediately before, on, and after the
sample cycle. At a same-cycle boundary, the PPU sample precedes bus-write lane
effects, so that write changes a later row. The profile names the layout
`BGR555_LE`; current runner metadata writes the equivalent spelling
`bgr555-le`. Both describe 240×160 pixels, a 480-byte row stride, and a
76,800-byte frame.

Capacity tests distinguish an admitted exact fit from a one-over refusal.
Refused captures or transactions check that machine state, canonical video
memory, frame data, and caller buffers remain unchanged. These semantic values
and postconditions are the evidence; output hashes only supplement repeatability
and do not stand in for them.

The 1006-cycle HBlank point and same-cycle sample order are selected Gamebloke
policy. CPU/DMA video-memory outcomes and costs remain the existing bus policy,
with no added PPU cycles. Hardware qualification remains `UNKNOWN`, and the
HBlank edge, DMA latch, and within-line visibility disputes stay open. These
local synthetic checks do not establish cycle accuracy or broad game
compatibility.

## Phase 10 PPU and Playable 0 verification

This guide describes the selected local PPU model and its original, BIOS-free
polling scenario. For the general CI workflow, lanes, and test-inventory rules,
see [Verifying Gamebloke](verify.md). For result JSON fields and validation
rules, see [the evidence contract](evidence-contract.md).

## Run the bounded checks

Configure the synthetic-only CI build once if `build/ci` is absent or belongs to
another source tree:

```sh
cmake --preset ci
```

Run the cheap selection before longer frame, DMA, runner, or local guest work:

```sh
sh scripts/verify-phase10-fast.sh
cmake -DSRC=. -DBIN=build/ci -DCASE=order -P tests/gates/phase10_selection.cmake
```

The fast command requires `build/ci/CMakeCache.txt` to bind to this source root,
builds only the focused `bus_test` target, runs the Phase 7/8/9 exact fast
closures on this same build, validates Phase 10 selection and runs exactly six
cases: `phase10.policy`, `phase10.policy.control`, `ppu.boundary`,
`ppu.registers`, `ppu.refusal`, and `phase10.selection.control`. A skipped or
unrun selected case is a failure. The order command checks the registered
fixture graph and its failing-predecessor control before longer cases.

The local Playable 0 command repeats the fast gate before local generation,
build, admission, guest evaluation, and controls:

```sh
sh scripts/verify-playable0-local.sh
```

This command refuses when `CI` is set. Its generated images and results stay in
the ignored `build/local-playable0/` tree and are not added to the ordinary CI
or ASan inventories. It uses only the in-tree original guest; it does not fetch
or admit a third-party fixture.

## Reproduce the Playable 0 invocation

The local gate generates the guest at
`build/local-playable0/generated/fixtures/owned-playable0.gba`. During its
`verify` case, it writes this exact input file:

```text
0 0
1450000 16
1730000 17
2010000 1
2290000 0
```

The rows mean neutral, RIGHT press, RIGHT+A hold, release RIGHT while A stays
pressed, then release A. These are logical pressed-key masks (`0` means no keys,
bit 0 is A, and bit 4 is RIGHT). The emulated KEYINPUT register is a separate
active-low value; the final neutral baseline reports `KEYINPUT=1023`.

The production CLI invocation uses a 2,808,960-cycle budget and writes a
headerless raw frame. The CMake gate parses the CLI's one-line JSON from stdout
and checks the output file's length and digest:

```sh
build/local-playable0/gamebloke-run \
  --rom build/local-playable0/generated/fixtures/owned-playable0.gba \
  --fixture owned-playable0 \
  --cycles 2808960 \
  --input-script build/local-playable0/playable0-verify/neutral-right-hold-release.txt \
  --video-output build/local-playable0/playable0-verify/neutral-manual-1.raw
```

The output writer creates files exclusively. For a later direct run, choose a
new output filename that does not already exist; the wrapper command manages its
own fresh verification directory.

For the baseline input, the recorded model result is `PASS`, mailbox case
`ABE80000` (decimal `2884108288`), five input events applied, zero pending,
final KEYINPUT `1023`, and 2,725,239 cycles. The frame is valid at 240×160,
with 76,800 bytes; its sample cycle is 2,528,064 and completion cycle is
2,725,184. The baseline generated guest SHA-256 is
`9114432ee8b722080709c7171fde5fe56f2300a7deaf0c77588f85defc5ee899`; the
baseline raw frame SHA-256 recorded by the prior verification is
`738607b7b0066b36b01d86f446dddfe5400d51d4ecf2b941babebe384e4bded0`.

The semantic evaluator checks an 8×8 marker at `(64, 80)` in BGR555 color
`0x03E0`. A changed final input of RIGHT (`16`) produces mailbox case
`ABF00000`, final KEYINPUT `1007`, and the marker at `(128, 80)` with the
expected color. Exactly 256 bytes differ between the two frames: the old and
new 8×8 marker regions, two bytes per pixel. Input-disabled, wrong-address,
wrong-color, and one-byte frame-tamper controls each fail with a named semantic
reason. The runner checks the full raw frame bytes and repeats fresh and
interleaved baseline runs.

The input file has press, hold, and release events, but this bounded scenario
returns one final frame rather than a presentation stream. Its evidence proves
the final guest mailbox, input accounting, and pixel response; it does not claim
that each intermediate input transition was displayed as a separately captured
frame.

## Inspect raw pixels and model limits

The frame is headerless little-endian BGR555: 240 pixels × 2 bytes = 480 bytes
per row, 160 rows, 76,800 bytes total. Pixel `(x, y)` starts at byte offset
`2 * (240 * y + x)`. For example, inspect the baseline marker at `(64, 80)`
without a host renderer:

```sh
od -An -tx1 -j 38528 -N 2 build/local-playable0/playable0-verify/neutral.raw
shasum -a 256 build/local-playable0/playable0-verify/neutral.raw
```

The marker color `0x03E0` appears as bytes `e0 03`. The raw file is separate
from the runner's JSON result. Use the JSON fields for guest status, mailbox
semantics, machine cycles, input counts, frame validity, and video digest; use
the raw file for pixel bytes. A direct CLI invocation prints one JSON line on
stdout. The CMake gate captures and validates that line in memory, then prints
a concise PASS summary; it does not persist the JSON line as a separate file.
Redirect stdout to a new file under the ignored build tree when preserving a
separate result artifact is useful.

Display modes 0–5 and regular/affine OBJ composition have partial deterministic
software-model support. The exact sources and dimensions vary by mode and are
not a claim of broad game compatibility; hardware qualification remains
`UNKNOWN`. In mode 3, disabled BG2 can produce a valid backdrop-only frame.
Explicitly unsupported controls such as forced blank, windows, color effects,
mosaic, or unsupported OBJ encodings produce `invalid` frames with a named
reason. A frame with fewer than 160 captured rows is `incomplete`. Neither
state exposes old or partial bytes as a fresh valid frame. A writer error is `HARNESS_FAIL` with
`video-output-failed`; the result names the writer failure and does not claim a
complete artifact. An unrequested frame has `raw_video.status: not-requested`.

Rows are sampled from canonical VRAM at the visible-line start boundary. When a
timed bus write and a row sample share a cycle, due PPU events are processed
before the write's register/memory effect, so that sample sees the prior
value. These are explicit project policies, not hardware latch claims. The
selected HBlank event is 1006 cycles after line start; it is classed as a
reference candidate and project-selected policy, linked to
[`disp-hblank-flag-edge`](../registry/disputes.json), and remains disputed with
hardware qualification `UNKNOWN`. See the Phase 10 research in the private
planning repository (`10-RESEARCH.md`) for the 1006/1007/1008 evidence limits.

Playable 0 is a direct-start polling guest. It does not use a BIOS, audio,
saves, host rendering, a physical controller, a display, or host-clock timing.
Its generated content is marked `local-only`, and the manifest leaves
redistribution `unknown`; do not commit or upload its bytes. G6 was accepted on
2026-11-19 for the scoped original terminal demo; see the Phase 10 evidence
ledger and owner review packet in the private planning repository
(`10-EVIDENCE.md`, `10-OWNER-REVIEW.md`).
The acceptance covers the visible original diagnostic scenario only and makes
no accuracy, rights, retail-compatibility, or hardware decision.
G4 BIOS-stub approval, G8 third-party fixture terms, hosted full-current-input
evidence, physical qualification, and publication authority remain separate
closed gates.

## Interactive Libretro local path

The separate continuous guest is built only under the ignored
`build/libretro-local/` directory by the local verification command:

```sh
bash scripts/verify-libretro-local.sh
sh scripts/play-playable0-local.sh --check
```

The Libretro module maps keyboard input to the original guest and emits frames
from the canonical machine. The dynamic frontend verifies that wiring and the
live input sequence. The Phase 10-10 historical Release baseline was 14.19
frames/second over 60 frames; its prior unprofiled runs ranged from 13.96 to
14.66 FPS, with RIGHT appearing after one guest frame (68.4 ms in that baseline).
The latest local verifier run measured 14.82 FPS over 60 frames and 67.147 ms
to show RIGHT. These core rates are below the guest's roughly 59.7 Hz display
cadence; the separate terminal preview is slower still. Link-time optimization
did not materially improve the core result; focused preview/transaction-copy
measurement remains the least disruptive optimization step.

`sh scripts/play-playable0-local.sh` is the RetroArch launch command when the
installed app is permitted to start. `--check` validates local paths,
architecture, isolated config and CLI arguments without opening a window. The
config, saves, state, history, logs and screenshots are isolated under
`build/libretro-local/retroarch/`; global RetroArch settings are not changed.
Right Arrow moves the marker, X presses GBA A, F1 opens the menu, and the menu's
Restart and Quit RetroArch actions reset and exit. The app uses the Gamebloke
module, never the mGBA core. Audio and save devices are not implemented.

The bounded installed-app smoke was attempted but macOS blocked LaunchServices
with `kLSNoLaunchPermissionErr` (“User doesn't have permission to launch the app
(managed networks)”). The app was denied before it ran. This remains historical
RetroArch evidence; no retry or policy bypass was attempted.

## Interactive terminal trial

The dependency-free terminal host uses the same Gamebloke dynamic module and
continuous guest. Its local command builds and verifies the module and guest,
runs bounded actual-module PTY checks, then launches the interactive view:

```sh
sh scripts/play-playable0-terminal.sh
```

Run the individual checks without leaving an interactive session, or run the
bounded PTY smoke directly:

```sh
sh scripts/play-playable0-terminal.sh --check
sh scripts/play-playable0-terminal.sh --smoke
bash scripts/verify-libretro-local.sh
```

These scripts refuse when `CI` is set before generating the local guest. The
generated guest, module, executable, and logs remain under ignored
`build/libretro-local/`. The verifier uses Python's standard library for its
PTY harness; no Python package or runtime library is added. The user-facing C
host itself uses the pinned Libretro header and POSIX APIs, with no runtime
dependency.

Use one ANSI color terminal at least 60 columns by 24 rows. `D`/`F` press and
release RIGHT, `J`/`K` press and release A, Space releases all, `R` resets, and
`Q` exits. Explicit release keys are needed because terminal input does not
provide key-up events. The host samples 240×160 callback frames into a 60×20
view. A bounded 30-frame PTY display sample measured 11.80 frames/second; a
separate 30-frame core callback smoke measured 15.10 frames/second. The earlier
14.19 FPS measurement came from a distinct 60-frame core test and is historical
context. All remain below the guest's roughly 59.7 Hz display cadence.

The PTY checks validate actual marker colors and movement, independent button
holds/releases, reset, malformed inputs, size/resize behavior, handled signals,
and terminal restoration. The owner has recorded G6 acceptance for the original
scoped terminal demo after completing the concrete trial recorded in the private
planning repository (`10-OWNER-REVIEW.md`).
That acceptance does not expand what the automated checks establish. The guest
stays project-authored, BIOS-free, and local-only; redistribution remains
unknown and unapproved. This does not establish retail compatibility, hardware
accuracy, or redistribution rights.

## Local-only gate evidence

Some Phase 37 gates read receipts and evidence under ignored `private/`, which a
fresh clone does not have. The gates covered here are the Phase 37 arm commands
(preflight, admitted, fast, measure-cost), the Phase 37 compare commands
(preflight, collect, ci-selector-check, validate) and
`scripts/verify-phase37-fast.sh`. Phase 41 does not consume that script: it
imports read-only helpers from `phase35_benchmark.py` and carries its own
private-evidence guard (see the In-game measurement section). On a fresh clone
each of them exits 2 with the reason `private-evidence-missing` and a message
saying the route is local-only. They create no directory and run no subprocess.
The unit tests build synthetic trees and never need `private/`, so CI proves the
refusal, not the measurement.

`tests/gates/phase35_benchmark.py` (owner-pinned) and
`tests/gates/phase36_profile.py` are deliberately outside this guard: they are
receipt-bound and not consumed by the Phase 40-41 gates. Observed on a fresh
clone, `phase36_profile.py` candidate and preflight exit 2 with
`unsafe-input-path`, and `phase35_benchmark.py validate` exits 2 with
`unsafe-output-directory`. None creates `private/` or prints a traceback.
`phase36_profile.py` hard-codes private roots (the receipt default and the
evidence directory) but creates directories there only in its capture paths.
`phase37_arm.py lane` is not private-dependent: CI runs it, and measure-cost
re-invokes it inside a clone that has no `private/`.

`phase37_arm.py validate` checks a retained receipt. It needs `--kind` and a
`--receipt` path, and accepts `--expect-sha256` and `--require-files`. Failures
exit 2 with one of these reason codes: report-malformed, receipt-wrong-schema,
receipt-malformed, receipt-not-passing, receipt-digest-mismatch, stale-digest,
stale-driver, receipt-ceiling-violated, receipt-path-escape. Retained reports
that are absent are listed rather than silently skipped, and the command still
exits 0. Phase 41 `validate` differs: without `--require-files` an absent
retained report is not listed as acceptable but reported as `validate partial`
with exit 5. This is a recorded difference between the two validators, not
reconciled. The command is hermetic and runs without `private/`.

## Arkanoid menu-to-game witness

Two registered tests carry the witness. `homebrew.rkanoid.witness` builds the
pinned, patched image in a supervised scratch, derives the oracle addresses from
the built ELF with the locked `nm` and `objdump`, and runs fresh-process driver
runs. `homebrew.rkanoid.witness-controls` is offline: synthetic-transcript
comparator controls, driver refusals, and toolchain and facts controls. Both
live in the diagnostics ARM group, admitted stage, Release only, and are
registered but DISABLED in any other arm configuration. The existing
`homebrew.rkanoid.gameplay` route is unchanged and is not an in-game witness;
its no-right control also presses START.

### Claim ceiling

On the patched fast-boot build, BIOS-none, ROM-only, headless, from fresh state,
the timed schedule moves the oracle from MENU to IN_GAME by the named bound;
both controls stay in MENU; a fresh replay reproduces the oracle result,
transition cycle and frame digest. The claim is "in-game entry state observed".
It is not a claim of compatibility, playability, original boot or splash
timing, audio, real-time speed, RetroArch or controller behavior, or gameplay
correctness beyond the entry state. Receipt label: direct state oracle (the
weaker frame-sequence fallback was not needed and is not used).

### Oracle

The pinned source has no menu or in-game variable (state is control flow). The
oracle uses two IWRAM witnesses read with `gbl_machine_peek`: the gBlocks data
(all zero until level setup runs, then every block word nonzero) and the
`C_Entry` return-address word in the user stack window (the return after the
menu call versus after the game call). MENU is positively observed before the
press, not inferred from zeros. Samples are taken at frame-completion cycles
plus the 264-cycle margin and require a VALID capture. Symbols, addresses and
masks are derived at build time and must equal
`tests/witness/rkanoid-witness-facts.txt`, which is bound to the image digest.
Menu input: START (mask 8), edge-triggered, polled once per frame, so the press
must follow menu entry and be held at least one frame.

### Schedule and bound

The constants live in `tests/gates/rkanoid_witness_oracle.cmake`.

- Press cycle 1100000: about 138000 cycles after menu entry (about 962000) and
  outside the poll window, so the press is a fresh edge.
- Hold of 3 frames: at least one poll window sees the press.
- First sampled epoch 3 and sample count 8: the sampled epochs are 3 to 10.
- Bound epoch 8: the first IN_GAME epoch is observed at 5, leaving about 4.8
  frames of slack from the press.
- WITNESS_MIN_STABLE 3: the minimum stable IN_GAME samples.

First-epoch rule: sampling starts at epoch 3 (deadline 1040072 cycles, after
menu entry at about 962000 and before the press), so the first sampled frame of
every run, both controls included, positively reads MENU. Epochs 0 to 2 precede
menu entry and are not sampled; the oracle keeps BOOT only as a defensive
classification (a BOOT sample inside the window fails).

Stability rule: WITNESS_MIN_STABLE (3) is the number of IN_GAME samples counted from the first IN_GAME epoch inclusive to the last sampled epoch, and every sample in that span must classify IN_GAME.

Bound arithmetic: the first IN_GAME epoch is observed at 5; a transition at
epoch 8 leaves the samples 8, 9, 10 (3, passes), a transition at epoch 9 leaves
2 and fails, so a drift of up to 3 frames in the transition passes and a drift
of 4 or more frames fails.

Sampling rule: every variant requests the same sample deadlines, compared for
exact equality, and the actual machine cycle of each sample is compared within a
small documented tolerance (64 cycles, far below one scanline) because the
guest may finish the instruction in flight differently. A fresh replay compares
both exactly and also asserts that the replayed first IN_GAME epoch and cycle
equal the first run's.

### Controls and negatives

Control A gives no input; control B holds A (mask 1) for the same duration.
Both use the same bound, deadlines and oracle, and both read MENU at every
sample. The gate carries six negative controls: bound one frame short of the
observed transition, press shorter than a frame, wrong bit, shifted state
address, corrupted replay input (one changed byte of the event list, caught by
the replay comparison, separate from wrong bit) and corrupted image byte. The
offline controls test also carries missing toolchain and missing `nm` or
`objdump` (visible FAIL, never a skip).

Replay policy: fresh process and machine per run; byte-identical output and
per-field equality. No frame digest or transition cycle is pinned in the repo
(it would prove repeatability only and break on unrelated PPU changes). The
local receipt lives under the ignored build directory.

### How to run

Configure and build with the diagnostics-arm preset (`cmake --preset
diagnostics-arm`, `cmake --build --preset diagnostics-arm`), then run
`ctest --test-dir build/diagnostics-arm -R "homebrew.rkanoid.witness"` (the
pattern selects both tests). The whole arm lane runs with `cmake --workflow
--preset diagnostics-arm`; its post step compares the junit file with
`tests/inventory/diagnostics-arm.txt`. Requirements: the locked toolchain under
`build/toolchains` and network access to the pinned source host; a missing
toolchain fails with `locked-toolchain-missing`. The receipt is written to
`build/diagnostics-arm/witness/rkanoid-witness-receipt.txt`.

### Trust note

Fetched upstream source is untrusted input. It enters only through the pinned
importer (size and Git blob id verified per file against the committed lock,
redirects refused), is compiled and has its own host checks run only inside the
supervised scratch that is deleted on exit, and never enters the repository.
Only derived facts (names, addresses, masks, cycle constants) are tracked. The
ELF text parsed by the gate comes from the locally built, sha-checked image
build, is matched with anchored patterns that must hit exactly once, is
range-checked, and reaches the driver only as validated arguments.

### Open limits

The linux-x64 locked toolchain archive ships `nm` and `objdump` like the arm64
archive: this is confirmed by the hosted linux arm lanes that passed on PRs
#16-#18 (2026-12-05). A difference in a future archive still fails visibly with
`locked-toolchain-tool-missing`. Phase 41
measures the workload and triages stop reasons; nothing here is a performance
claim.

## In-game measurement

`tests/gates/phase41_measure.py` measures the exact Phase 40 menu-to-game
workload headlessly with the C driver `rkanoid_measure` (built in the
diagnostics ARM tree) and records a receipt in ignored storage. It is a local
characterization. It is not a gate and carries no speed verdict.

### Claim ceiling

The measured subject is the patched fast-boot build (image sha256
`b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`), on one
host, headless, BIOS-none, ROM-only, from fresh machine state. There is no
frontend, audio, adapter, hardware or real-time claim, and no claim about a
hosted runner. Any speed number means this workload, this host and this build.
Throughput far below real time is reported as a fact, not as a pass or a fail;
the real-time ratio and the guest frame rate are context only. The receipt
states the same ceiling in a `ceiling` object, and `validate` refuses any
receipt whose ceiling differs from the pinned text.

### Workload and window

The schedule is derived from the Phase 40 oracle constants in
`tests/gates/rkanoid_witness_oracle.cmake` and the facts file
`tests/witness/rkanoid-witness-facts.txt` (the input events are START pressed at
cycle 1100000, held 3 frames, then released). The window runs from fresh state
to the epoch-10 sample deadline. The timed region starts after the input
timeline is set, so it includes menu time before the press and is not gameplay
frames only. Each series is matched pairs in ABBA order: the plain `core`
variant against one capture variant (`core-pcm` or `core-video-hash`), six pairs
per series, 24 launches. Every launch is a fresh process, and all launches must
agree exactly on the image digest (equal to the pinned image), the events
digest (equal to the digest of the canonical events text), the epoch reached,
final cycles, retired instructions, frame digest and RAM digest. A Phase 40
witness run on the same schedule must report the same image digest, events
digest, final cycles, frame digest and RAM digest (the witness cross-check).
Retired instructions are not compared with the witness, because the witness
output does not report them; the receipt records that as `not_compared`.

### How to run

Local only: the fixture is in the ignored `private/` tree, so a fresh clone
refuses with `private-evidence-missing`.

```sh
python3 -B tests/gates/phase41_measure.py measure
python3 -B tests/gates/phase41_measure.py validate --kind measurement \
  --receipt private/phase41-measurement/evidence/RUN/measurement.json --require-files
python3 -B tests/gates/phase41_measure.py control-stop
```

`measure` builds `rkanoid_measure` and `rkanoid_witness` in `build/diagnostics-arm`
(locked toolchain under `build/toolchains` and the pinned source host are
required), runs the series and prints the receipt path. Evidence is written under
`private/phase41-measurement/evidence/`.

`validate` is hermetic and private-free. For a `measured` receipt it checks, and
refuses with a stable code otherwise:

- the schema, the exact key set (an unknown key anywhere in the top level,
  `workload`, `driver` or `guest_work`, including any verdict or claim key, is
  refused), the types, and the pinned `ceiling` object;
- that `workload.image_sha256`, `guest_work.image_sha256` and the retained
  fixture row equal the pinned image digest, and that the schedule, press and
  release cycles, `last_epoch`, `deadline_cycle`, the events digest and the two
  schedule-source digests equal what the current oracle and facts files derive
  (`receipt-workload-mismatch`);
- that `series` has the exact matched-pair labels, `variants` is not empty and
  has the four expected variants, and the witness cross-check values equal
  `guest_work`;
- that `retained_reports` holds exactly the driver, fixture, oracle, facts,
  witness driver, witness cross-check and one record row per sample, with no
  other row, and that every path stays inside the permitted repository roots;
- `stale-driver`: the receipt matches this script (`task_driver_sha256`) and
  the driver binary (`driver.sha256` equals the retained driver row and, when
  the built binary is on disk, its current digest);
- every retained file that is present still has its recorded digest and size
  (`stale-digest`), and every present record is re-parsed and must back the
  receipt numbers for its sample (`receipt-record-mismatch`).

With `--require-files` an absent retained file is refused
(`retained-report-absent`). Without it, absent files do not pass: the command
prints `validate partial` with the absent names and exits 5, and only a run that
found every file prints `validate ok` and exits 0. `validate` re-reads the
repository files it compares to, so a receipt is also stale after the oracle or
facts change.

`control-stop` runs the real driver on a generated SWI diagnostic to prove the
stop recorder against a real stop. Its `--scratch` directory must be a
subdirectory under `build/` and outside the build tree.

Phase 41 `validate` reports `partial` (exit 5) when retained reports are absent
and `--require-files` is not given, while Phase 37 `validate` lists absent
retained reports and exits 0; the difference is recorded, not reconciled.

Exit codes: 0 measured (or `validate ok`); 2 refusal (including
`private-evidence-missing`); 3 owner decision; 4 a stop was recorded and the
measurement did not complete; 5 `validate partial`. A harness refusal
(`pair-gap-invalid`, `driver-deadline-mismatch`, `guest-output-mismatch`,
`witness-crosscheck-mismatch`, a path refusal) exits 2 and writes no receipt.
Paths are checked before the first launch, so a path refusal never discards a
finished series. A receipt is bound to the driver binary built at measure time
and to this script, so it must be re-measured after a rebuild or an edit to the
script: `stale-driver` means the script digest, the recorded driver digest or
the built driver binary no longer matches the receipt.

### Stops and the owner decision

Every stop met by a launch (a guest or CPU stop, a driver run refusal, a
timeout, a nonzero driver exit or malformed driver output) is recorded in the
receipt `stops` list with its cause, and a recorded stop ends the series with
exit 3 or 4 and a receipt; an empty list carries the exact statement `no stop
met; ended at cycle budget`. A driver run refusal (`run-refused`, a non-OK run
status or an audio-capture-begin failure) is reported as such, never as a guest
stop. Harness-level refusals listed under the exit codes abort with exit 2 and
write no receipt, so the receipt `error` field is always null. The CPU stop reason tells SWI
and IRQ stops apart (`GBL_CPU_STOP_SWI_NO_BIOS` versus `GBL_CPU_STOP_IRQ_NO_BIOS`).
A BIOS-none stop (a CPU stop reason of any of the no-BIOS values) ends the run
with exit 3 and writes `OWNER-DECISION.md` next to the receipt, naming the stop,
the schedule and the options. That is a blocking-human decision: no HLE, no BIOS
bytes, no retry and no schedule change is added to work around it. Phase 41
observation: no stop was met on the measured path, and no `OWNER-DECISION.md`
exists.

### Dated characterization

Dated 2026-12-05, Darwin arm64, Release build (`-O3 -DNDEBUG`), one host, one
run (`run-20261205T223514Z-dd749276`, receipt
`private/phase41-measurement/evidence/run-20261205T223514Z-dd749276/measurement.json`,
accepted by `validate --kind measurement --require-files`): a characterization
of this workload on this host, not a performance claim.
The window is 3006347 guest cycles (about 10.7 frames), 335358 retired
instructions. Elapsed is wall time of the timed region over six launches per
variant; guest FPS is frames of 280896 cycles per wall second.

| Series and variant | Elapsed median (s) | Elapsed min to max (s) | Spread (s) | Guest FPS median | Guest FPS min to max |
| --- | --- | --- | --- | --- | --- |
| core-pcm, core | 1.710 | 1.390 to 2.320 | 0.929 | 6.29 | 4.61 to 7.70 |
| core-pcm, core-pcm | 1.952 | 1.660 to 2.769 | 1.109 | 5.49 | 3.87 to 6.45 |
| core-video-hash, core | 1.388 | 1.377 to 2.116 | 0.739 | 7.71 | 5.06 to 7.77 |
| core-video-hash, core-video-hash | 1.391 | 1.375 to 1.526 | 0.151 | 7.69 | 7.01 to 7.78 |

| Series | Paired delta signs (capture minus core) | Median paired delta (ms) | Capture output |
| --- | --- | --- | --- |
| core-pcm | + + + + + + | +296.2 | 23484 PCM bytes |
| core-video-hash | + + - + - - | -1.4 | 11 frame hashes |

Plain reading. PCM capture separates from the plain run: all six pairs are
slower, by about 17 percent of the plain median elapsed time in this run (about
20 percent in the two earlier runs of the same day). The plain runs in this run
are much noisier than in those runs (spreads up to 0.9 s); no cause is claimed.
The video-hash series is not separable: the signs are mixed and the median
paired delta (-1.4 ms) is far smaller than the spread of the plain runs in the
same series. Across the three measured runs of this day the video-hash median
paired delta was -15.4 ms (six of six pairs negative), +3.3 ms (five of six
positive) and -1.4 ms (three of six positive); the series is not separable and
no verdict and no cause is claimed. The guest runs at roughly 13 percent of
the real-time rate on the video-hash plain variant (a ratio of about 0.13
against 16777216 cycles per second, context only). For this Phase 41 dated
characterization, this table is the only place the measured numbers are
written; the receipt holds them in the ignored tree. The Phase 55 post-fix
re-profile below is a separate, later characterization recorded in
`55-REPROFILE.md`.

#### Post-fix re-profile, 2026-12-10 (Phase 55)

Dated 2026-12-10, Darwin arm64, Release build (`-O3 -DNDEBUG`), one host, one
run (`run-20261210T205014Z-a464974d`, receipt
`private/phase41-measurement/evidence/run-20261210T205014Z-a464974d/measurement.json`,
accepted by `validate --kind measurement --require-files`): a characterization
of this workload on this host after the two v13 fixes, not a performance claim.
The window is 3006347 guest cycles (about 10.7 frames), 335358 retired
instructions; the guest-work counters are recorded in `55-REPROFILE.md`. Guest
FPS is frames of 280896 cycles per wall second.

| Series and variant | Guest FPS median | Guest FPS min to max | Real-time ratio median | Real-time ratio min to max |
| --- | --- | --- | --- | --- |
| core-pcm, core | 23.68 | 23.58 to 23.85 | 0.3964 | 0.3948 to 0.3993 |
| core-pcm, core-pcm | 20.48 | 20.37 to 20.64 | 0.3429 | 0.3411 to 0.3455 |
| core-video-hash, core | 23.64 | 23.29 to 23.85 | 0.3958 | 0.3899 to 0.3993 |
| core-video-hash, core-video-hash | 23.49 | 23.33 to 23.86 | 0.3933 | 0.3906 to 0.3994 |

The exact derived cadence is 59.7275 Hz (16,777,216 / 280,896); 59.737 Hz is the
nominal GBATEK value. This is a characterization with no speed threshold, no
pass/fail, and no delta across workloads. It reports no new speedup; the Phase
43 `compare` result (`improvement-verified`) is prior same-workload evidence.

### Follow-on, not started

These are recorded only. None is started, and each is promoted only when the
evidence below shows a leaf above about 20 percent of sampled time on the
in-game workload with same-runner repeatability.

- Re-profile the in-game workload. Evidence: the retained Phase 36 records and
  the Phase 37 comparison records cover the title workload only. Done in Phase
  55: the post-fix re-profile above used the existing `phase41_measure.py` /
  `phase43_profile.py` harnesses and is recorded in `55-REPROFILE.md` and
  `#dated-capture-phase-55`.
- Hosted-runner variance study. Evidence: this characterization is one local
  host. Defer: no speed gate exists, so hosted variance changes no decision;
  promote before any speed gate is proposed.
- Real-time throughput toward the hardware frame rate. Evidence: the real-time
  ratio above is context only. Defer: a future requirement outside this phase.
- Cost of the PCM and video-hash capture paths. Evidence: the capture
  separation above. Promote if the PCM cost is the largest leaf in a profile;
  defer otherwise, since capture cost is reported here as a characterization,
  not a target.

### CI scope

Hosted CI runs only the hermetic unit tests, registered as
`gates.phase41.measure.unit`. There is no speed gate, no threshold and no
private evidence in CI. The measurement and its validation are local.

## In-game profile

`tests/gates/phase43_profile.py` profiles where the core spends host time while
the exact Phase 40 menu-to-game workload runs headlessly, and decides from the
counts whether a bounded fix is warranted. It is a dated characterization, not a
gate. The raw samples live in ignored storage and are never tracked; this
section and the tracked decision record carry only symbols, counts and digests.

### Profile claim ceiling

The claim is exactly this, and no wider:

> this fixture only (patched fast-boot Arkanoid image, sha256 `b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`), one host class (Darwin arm64) and the Release core profile (agb, direct-start, BIOS none, ROM only, no save); no real-time, frontend, audio, hardware or hosted-runner claim

The profile is local-only because the fixture lives in ignored private storage.
It carries no speed verdict and no pass or fail on elapsed time.

### Profile window and method

- Window: fresh machine state to epoch 190 (the last epoch), final cycles
  53,567,627 and retired instructions 5,963,298, at least 3.0 s of guest time
  after the bound IN_GAME epoch. The window includes the menu epochs (about 3
  percent of the epochs) and the first tens of milliseconds of launch.
- Sampling: `sample(1)` at 1 ms on a fresh process of the retained driver copy,
  exclusive (self) counts per symbol and image, merged across driver threads.
  Names come from the symbol table with no line numbers; inlined callees are
  attributed to their host function.
- Bar: a leaf is promoted only if it clears 20 percent of sampled time in every
  capture. Three captures were taken.
- Guest work was equal in every capture and in every later comparison: image
  sha256 `b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`,
  events sha256 `a14f141bd5bd4e432a05b7e3d5b37ad353f6a52cb34bdfdf11d2caf815a05a35`,
  frame sha256 `3f94b814cf212282e272f23da2281a66706d94b7538f2d153cb969524922a398`,
  RAM sha256 `08bea45a...3e46` (full digest in the decision record), driver
  sha256 `187f05c9c0af71bd3fc688e0258981a75592e8f3ad5a74a7bcf78ff349dbaf76`
  and Mach-O UUID `9D459103-E8DC-33C0-8F7B-CB6CD279AC50`.
- The frame and RAM digests are constant across the idle in-game window, so they
  establish repeatability, not an independent oracle. That is why cycles,
  retired instructions, the core-pcm digest and the witness cross-check are also
  required for any fix.

### How to run the profile

```sh
python3 -B tests/gates/phase43_profile.py capture --captures 3
python3 -B tests/gates/phase43_profile.py validate-receipt --receipt RECEIPT
python3 -B tests/gates/phase43_profile.py decide --receipt RECEIPT --out RECORD
python3 -B tests/gates/phase43_profile.py validate-decision --record RECORD
python3 -B tests/gates/phase43_profile.py prof03-gate --decision RECORD --leaf SYMBOL
python3 -B tests/gates/phase43_profile.py build-variant --rev REVISION --name NAME
python3 -B tests/gates/phase43_profile.py compare --baseline-driver D --baseline-witness W \
    --baseline-rev R --candidate-driver D --candidate-witness W --candidate-rev R \
    --reference-receipt RECEIPT --pairs 6
```

Exit codes: 0 ok, 2 refusal (the refusal line names a stage and a reason code),
5 for a `validate-receipt` that passed but found retained reports absent.
Raw evidence lives under the ignored `private/phase43-profile` tree. A fresh
clone has no private evidence, so `capture` refuses with
`private-evidence-missing`. The old Phase 41 receipt reports `stale-driver`
after the driver rebuild and is not repaired. `build-variant` and `compare`
exist because a leaf was promoted; they build a committed revision in its own
build directory and run matched ABBA pairs after an equal-guest-work stage.
`decide` refuses a receipt captured with `--driver` or from a non-Release
build. A variant directory is one-shot: a failed `build-variant` removes its
partial directories, and a successful one writes `variant.json` (revision and
binary digests) next to the driver. `compare` requires each revision to resolve
to a commit, checks it against that file when present, and records the result
as `baseline_rev_binding` and `candidate_rev_binding` (`variant-sidecar` or
`unbound`).

### Decision record

The tracked record is
`.planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-DECISION.md`.
A hermetic unit test recomputes it from its counts and compares this section
with it. The record must list enough leaves that, in at least one capture, the
samples left unaccounted for (total minus unresolved minus listed) stay below
the bar, so a leaf at or above the bar cannot be omitted unnoticed;
`validate-decision` refuses the record otherwise, and `decide` lists leaves
beyond the top eight until the rule holds.

Recorded verdict: promote.

Promoted leaves: `__bzero`, `_platform_memmove`.

Top leaves, count and percent of sampled time per capture (captures 01, 02, 03):

| leaf | image | capture 01 | capture 02 | capture 03 |
| --- | --- | --- | --- | --- |
| `_platform_memmove` | libsystem_platform.dylib | 7742 (39.8) | 7883 (40.1) | 8082 (40.6) |
| `__bzero` | libsystem_platform.dylib | 6635 (34.1) | 6622 (33.7) | 6604 (33.2) |
| `gbl_machine_time_copy_preview` | rkanoid_measure | 1641 (8.4) | 1657 (8.4) | 1707 (8.6) |
| `gbl_machine_commit_time_checked` | rkanoid_measure | 712 (3.7) | 701 (3.6) | 726 (3.6) |
| `gbl_ppu_bind_prepared_registers` | rkanoid_measure | 295 (1.5) | 262 (1.3) | 308 (1.5) |
| `gbl_audio_state_equal` | rkanoid_measure | 276 (1.4) | 291 (1.5) | 252 (1.3) |

Total samples per capture: 19,450, 19,663 and 19,913.

Nearest in-driver callers (capture 01): `_platform_memmove` is reached from
`gbl_machine_prepare_operations_audio_internal` (6378) and
`gbl_cpu_build_time_operations` (1363); `__bzero` is reached from
`gbl_machine_time_copy_preview` (5900) and `gbl_cpu_run_audio` (733).

### Bounded fix outcome

PROF-03 was triggered: two leaves cleared the 20 percent bar in every capture.
Each fix is one commit, kept only after a matched-pair series on unsampled
Release builds with identical guest work (cycles, retired instructions, frame,
RAM, events, core-pcm digest, Phase 41 window and the witness cross-check). The
two series were measured separately on different builds and host load, so their
figures are not additive.

- `_platform_memmove`: kept (commit `24870e5`, improvement-verified). Median
  paired gain 8.38 s (33.07 percent of a 25.34 s median), min 7.52 s, max
  13.995 s; baseline spread 6.98 s, candidate spread 0.81 s; 6 pairs. A dated,
  one-host, one-series characterization of this fixture.
- `__bzero`: kept (commit `d633eff`, improvement-verified). Median paired gain
  8.80 s (52.16 percent of a 16.87 s median), min 8.38 s, max 9.03 s; baseline
  spread 0.20 s, candidate spread 0.45 s; 6 pairs, measured on top of the first
  fix. A dated, one-host, one-series characterization of this fixture.

Both changes passed the full suites (diagnostics-arm, ci, the Phase 37 fast
script and the sanitizer lane in the container). They make no claim about
real-time throughput, a frontend, audio, hardware or a hosted runner, and CI
sets no threshold from them.

### Profile CI scope

CI runs only `gates.phase43.profile.unit`. It is hermetic, uses no private
evidence, sets no speed threshold, and checks the tracked decision record and
this section. The real captures and the matched-pair series are local-only.

### Dated capture (Phase 55)

Dated 2026-12-10, Darwin arm64, Release build (`-O3 -DNDEBUG`), one host, one
capture run (`run-20261210T205033Z-517276ed`, receipt
`private/phase43-profile/evidence/run-20261210T205033Z-517276ed/capture.json`,
accepted by `validate-receipt --require-files`). Three captures at epoch 190
(final cycles 53,567,627 and retired instructions 5,963,298, the same window as
the Phase 43 profile). Top exclusive leaves, count and percent of sampled time
per capture (captures 01, 02, 03):

| leaf | image | capture 01 | capture 02 | capture 03 |
| --- | --- | --- | --- | --- |
| `gbl_machine_time_preview_assign` | rkanoid_measure | 1790 (25.9%) | 1761 (24.8%) | 1782 (25.5%) |
| `_platform_memset` | libsystem_platform.dylib | 1603 (23.2%) | 1588 (22.4%) | 1504 (21.5%) |
| `gbl_machine_commit_time_checked` | rkanoid_measure | 726 (10.5%) | 737 (10.4%) | 784 (11.2%) |
| `gbl_machine_time_load_preview` | rkanoid_measure | 425 (6.1%) | 462 (6.5%) | 455 (6.5%) |
| `gbl_audio_state_equal` | rkanoid_measure | 267 (3.9%) | 313 (4.4%) | 316 (4.5%) |
| `gbl_machine_prepare_operations_audio_internal` | rkanoid_measure | 233 (3.4%) | 267 (3.8%) | 247 (3.5%) |
| `gbl_cpu_time_preview_matches_machine` | rkanoid_measure | 230 (3.3%) | 280 (3.9%) | 234 (3.3%) |
| `gbl_ppu_prepared_registers_valid` | rkanoid_measure | 131 (1.9%) | 141 (2.0%) | 185 (2.6%) |
| `gbl_ppu_project_composed_row` | rkanoid_measure | 182 (2.6%) | 137 (1.9%) | 155 (2.2%) |

Total samples per capture: 6,916, 7,105 and 7,001.

These leaves are a characterization of this window, not a promotion decision and
not a speed threshold. The profile claim ceiling above still applies; raw
captures stay in ignored `private/`.

## x86_64 profile capture (Phase 69)

### x86_64 profile method

The x86_64 profile is produced by `tests/gates/phase69_profile.py` on a
GitHub-hosted ubuntu-26.04 x86_64 runner. It is a dated characterization of the
Phase 69 scripted-play workload beside the arm64 record; arm64 and x86_64
numbers are never pooled.

- Host: the ubuntu-26.04 x86_64 GitHub-hosted runner. The receipt records the
  runner image, the CPU model and the kernel.
- Tool: `perf record -g` when the runner permits sampling; otherwise
  `valgrind --tool=callgrind` with `callgrind_annotate --inclusive=no`. The
  receipt names the tool that actually ran and, for a fallback, the reason
  (`perf-failed`, `perf-empty` or `perf-unavailable`). `perf` is best effort
  because hosted runners set `perf_event_paranoid=4`; the runner's capabilities
  are never widened.
- Build: Release with `-O3 -DNDEBUG -g` (the `profile` preset). The receipt
  records the build type, the release flags and the compiler version line, never
  the compiler path.
- Workload: the scripted-play run of the bundled MIT `rkanoid-fast-smoke`
  fixture: 40 runs, Start at run 5 for three runs, A at run 8 and Right at run
  10 for two runs each. The receipt records the fixture SHA-256, the frame
  count, the schedule and the label.
- Cost unit: a leaf's `self` is a perf row percentage in parts per million
  (`total_self = 1,000,000`) or a callgrind instruction count (`total_self` is
  the sum). `share_ppm = self * 1000000 // total_self` in both cases.
- Bar: a leaf is dominant when it clears 20 percent of `total_self`. The
  verdict is `dominant` with the first such leaf, otherwise `no-dominant-cost`.
  `no-dominant-cost` is a passing verdict that forces a revision of the Phase 70
  speed-step list before step 3; it is never an error.
- The receipt is sanitized: it carries no path, home directory, private tree
  token, ROM name or credential. Raw perf and callgrind output stays in the
  ephemeral work directory and is never uploaded.

Before merge, push a `gsd/phase-69-*` branch to trigger the workflow. After
merge, dispatch it by hand:

```sh
gh workflow run profile.yml
```

Download the artifact and validate the receipt:

```sh
python3 -B tests/gates/phase69_profile.py validate --receipt 69-PROFILE-x86_64.json
```

The record makes no real-time, frontend, audio, hardware, Deck or speed verdict
claim.

### Dated capture (Phase 69)

Dated 2026-12-18, `ubuntu-26.04` GitHub-hosted runner, x86_64, Release build
(`-O3 -DNDEBUG -g`, `cc (Ubuntu 15.2.0-16ubuntu1) 15.2.0`), one callgrind
capture (`valgrind-3.26.0`; `perf record` failed on the hosted runner, so the
receipt records `fallback_reason: perf-failed`). Workload: the bundled
`rkanoid-fast-smoke` fixture (sha256
`b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`), 40 runs,
schedule `runs=40,start=5:3,a=8:2,right=10:2`, label `profile`. The sanitized
receipt is `69-PROFILE-x86_64.json` in the Phase 69 directory and validates with
`tests/gates/phase69_profile.py validate`.

Top three self leaves (instruction counts and share of `total_self`):

| leaf | self (instructions) | share |
| --- | --- | --- |
| `gbl_ppu_project_composed_row` | 1,612,482,911 | 19.09% |
| `gbl_cpu_run_audio_path` | 1,365,508,968 | 16.17% |
| `gbl_bus_quote_waitcnt` | 588,364,840 | 6.97% |

Verdict: `no-dominant-cost` (no leaf clears the 20 percent bar). This is a
passing verdict that forces a Phase 70 revision of the speed-step list; it is
not an error. The x86_64 record is a dated characterization beside the arm64
records, and arm64 and x86_64 numbers are never pooled. It carries no
real-time, frontend, audio, hardware, Deck or speed verdict claim.

## Phase 75 attribution profile method

`tests/gates/phase75_profile.py` produces the dated re-profile (PROF-02). It is
a characterization of one owned workload on one x86_64 host, not a gate, and it
carries no speed verdict.

- Host: the native `ubuntu-26.04` x86_64 GitHub-hosted runner. The receipt
  records the runner image, CPU model, and kernel; a non-x86_64 host is refused.
- Tool: `valgrind --tool=callgrind` with
  `callgrind_annotate --inclusive=no --auto=no`. The receipt names the tool and
  its version.
- Build: the `profile-attribution` preset, Release with
  `-O3 -DNDEBUG -g -fno-inline`. `-fno-inline` keeps callees as separate leaves;
  the optimized flags alone are refused with `wrong-build-identity`. Absolute
  counts from this build are not comparable to the optimized build; only shares
  and the dominance verdict are meaningful.
- Window: two callgrind captures of the same input schedule, at 300 frames
  (warm-up) and 600 frames (total). Because the build and schedule are identical
  the first 300 frames cancel, leaving a 300-frame measured window. This is the
  documented fallback from a 1200-frame total, which exceeded the bounded
  callgrind process timeout on the native runner; the receipt records the window
  it used rather than clamping a timed-out capture.
- Subtraction rule: subtract the integer `self` instruction counts per symbol
  and recompute `share_ppm` from the subtracted total. Percentages are never
  subtracted, and a negative remainder is refused with
  `receipt-subtraction-mismatch` instead of being clamped.
- Cost unit: a leaf's `self` is a callgrind instruction count and `total_self`
  is the sum of the recorded leaves; `share_ppm = self * 1000000 // total_self`.
- Cluster mapping: each leaf is mapped by symbol prefix to `ppu` (`gbl_ppu_`),
  `bus` (`gbl_bus_`), `cpu_loop` (`gbl_cpu_`), or `audio` (`gbl_audio_`);
  everything else is `other`. The mapping is recorded in the receipt so a reader
  can audit it.
- Bar: a leaf is dominant when it clears 20 percent of `total_self`. The
  producer computes the verdict and `validate` recomputes it; `no-dominant-cost`
  is a passing verdict, never an error.
- Sanitization: every receipt is scanned with `scan_paths`; raw callgrind output
  stays in the ephemeral work directory and is never uploaded.

Validate either dated receipt (hermetic, no host, no network):

```sh
python3 -B tests/gates/phase75_profile.py validate \
  --receipt .planning/workstreams/bios-less-service-path/phases/75-re-profile-deck-core-measurement-and-decision-gate/75-PROFILE.json
python3 -B tests/gates/phase75_profile.py validate \
  --receipt .planning/workstreams/bios-less-service-path/phases/75-re-profile-deck-core-measurement-and-decision-gate/75-PROFILE-HALT.json
```

The producer is `.github/workflows/profile75.yml`. The two workloads (rkanoid and
the owned HALT loop) are reported separately and never pooled. A macOS arm64
`sample`/`xctrace` and `/usr/bin/time -l` cross-check is recorded in
`75-PROFILE.md`; it is a different tool, host, and unit and is never pooled with
the x86_64 callgrind counts. The profile is a characterization: it does not show
a speed verdict, real-time throughput, frontend presentation, or Deck behavior.

## Phase 75 build-configuration A/B method

`tests/gates/phase75_ab.py` produces the build-configuration A/B (PROF-05). Its
only gate is identical output; the factor is characterization and wall time
never gates.

- Variants inherit the `ci` lane and add exactly one named lever over the
  baseline Release flags `-O3 -DNDEBUG`: `ab-baseline` (`-O3 -DNDEBUG`),
  `ab-lto` (`-flto`), `ab-march` (`-march=x86-64-v2`), and the PGO pair
  `ab-pgo-generate` then `ab-pgo-use` (`-fprofile-use=<pgo-data>
  -Wno-missing-profile`). The PGO pair counts as one lever; the absolute profile
  directory is normalized to `<pgo-data>` before recording.
- Only `-march=x86-64-v2` is accepted. `-march=native` is refused with
  `march-native-refused`, and any other `-march` with `march-unsupported`. Any
  second differing flag is refused with `build-delta-mismatch`.
- Identical-hash gate: every variant runs the pinned 20-frame `rkanoid-fast-smoke`
  workload and the 6-frame owned HALT loop and must reproduce the Phase 70 video
  SHA-256, PCM SHA-256, semantic state, and guest-work counters. A difference is
  `receipt-fixture-mismatch`.
- Paired ABBA: baseline and variant run in one session over a 1200-frame rkanoid
  workload with alternating order. The factor is
  `factor = baseline_median / variant_median`; a factor above 1 means the
  variant is faster, and the raw medians are recorded beside it.
- Validate: `python3 -B tests/gates/phase75_ab.py validate --receipt
  .planning/workstreams/bios-less-service-path/phases/75-re-profile-deck-core-measurement-and-decision-gate/75-AB.json`.

The producer is `.github/workflows/ab.yml`. The native `ubuntu-26.04` x86_64
runner is the timing host; the container `ab` mode prints
`ab-timing-unrepresentative` and runs only the hash gate off native x86_64, so an
emulated host can never write a timing factor. The record is a characterization:
it does not show a speed verdict, a threshold, Deck behavior, audio content
(both fixtures are silent), or real-time throughput.

## Phase 75 decision gate

The gate is one pure function, `phase75_ab.decide`, over exact `Fraction`
arithmetic. It prints every factor, the literal sum, the required value, the
corrected gap, the PPU ceiling, the frontend factor, and the verdict. The
operator is the literal arithmetic sum of the named lever factors, not a
multiplicative product:

```
frontend_factor    = core_ratio_deck / realtime_ratio_deck_retroarch
gap                = 1 / core_ratio_deck
ppu_ceiling        = 1 / (1 - ppu_cluster_share)
required_lever_sum = (1.0 / core_ratio_deck) x 1.25
lever_sum          = lto + march + pgo          (literal arithmetic sum)
path_a             = core_ratio_deck < 1.0 and lever_sum >= required_lever_sum
frontend_track     = frontend_factor > 1.15
path               = "A" if path_a else "B"
```

- Path A requires median `core_ratio_deck` **below** 1.0 and the named lever
  factors summing to at least `(1.0 / core_ratio_deck) x 1.25`; otherwise Path B.
  `core_ratio_deck` exactly 1.0 is not Path A.
- A `frontend_factor` above 1.15 opens a frontend track regardless of Path A or
  Path B; exactly 1.15 does not.
- The corrected gap is `1 / core_ratio_deck`. The 2.11x figure from 28.316 FPS
  and the retired 5.35x Deck-versus-Mac figure are historical observations, not
  the corrected baseline. The Phase 72 `realtime_ratio: 0.474` is on the retired
  startup-burst workload and old build and is not the comparable frontend ratio.
- Without the measured Deck headless receipt (`--deck`) and the RetroArch
  summary (`--retroarch`), the gate refuses `gate-blocking-human` and exits 2. It
  records no Path A or Path B until the measured, unedited Deck records return,
  and the phase-end `checkpoint:human-verify` is the only place the verdict is
  taken. A missing record or a refusal is recorded as the result and the phase
  stays In Progress; the gate is never taken on an estimate.

### Deck handoff

`75-DECK-HANDOFF.md` in the phase directory is the one executable owner handoff
and resume path. It carries the prerequisites (Desktop Mode, AC power, the Steam
power/TDP setting recorded, an otherwise-idle host, one session), the transfer
contents, the preflight, the pre-declared three-run protocol (one
`headless --runs 3` invocation with no retries plus one RetroArch kit run on the
same build and workload), the exact headless and RetroArch commands, the host
capture, the return format, the stop conditions, the method limits, and the
resume command. The headless run discards 60 of 960 frames (900 measured) and
reports median `core_ratio_deck` from the runner's own `CLOCK_MONOTONIC` span;
the RetroArch run keeps its 300-frame discard of a 1200-frame window. Both
windows are recorded, and the difference is stated.

The handoff is `blocking-human` by design: no Deck access occurs here, and no
Deck result is claimed until the owner returns the measured records.

## Speed steps proof and characterization (Phase 70)

Phase 70 changes two CPU hot-path details: each direct CPU unit quotes its bus
accesses once per run (SPD-01), and the run loop stops zeroing the
`time_operations` and `trace_records` records it never reads (SPD-02). Behavior
is proven identical separately from speed.

### Identical-hash proof

`tests/gates/phase70_proof.py compare` runs a before runner built from the
pinned Phase 70 start revision `795dc49e384433b774790615e76f4b83ca034c14` and
an after runner from the current tree. It runs each runner twice per fixture in
fresh processes, requires each runner's own repeats identical, then requires
before == after on the raw video SHA-256, the PCM SHA-256, the semantic state,
and the guest-work counters. The two fixtures are the bundled MIT
`rkanoid-fast-smoke` and the generated `owned-halt-loop`. The validated receipt
is `70-PROOF.json` in the Phase 70 directory:

```sh
python3 -B tests/gates/phase70_proof.py compare \
  --before-runner <before>/gamebloke-run \
  --after-runner <after>/gamebloke-run \
  --before-build-dir <before-build> \
  --after-build-dir <after-build> \
  --before-revision 795dc49e384433b774790615e76f4b83ca034c14 \
  --after-revision <current> \
  --fixture id=rkanoid-fast-smoke,path=<rkanoid>,frames=20,audio-cycles=5616640 \
  --fixture id=owned-halt-loop,path=<halt-loop>,frames=6,cycles=1685374,audio-cycles=1684992,profile=profiles/agb-hle.json \
  --output 70-PROOF.json
python3 -B tests/gates/phase70_proof.py validate --receipt 70-PROOF.json
```

The HALT-loop spec carries `cycles=1685374`, two cycles before the sixth frame
boundary. A true HALT wait advances straight to the cycle horizon, so a budget
that lands exactly on the boundary leaves the next frame incomplete; ending two
cycles early keeps the sixth frame complete and still runs the documented
six-frame window. The receipt records the `frames` window and the actual
`budget_cycles`.

The `homebrew.rkanoid.phase70-proof` diagnostics stage does not call
`phase70_proof.py check`. It runs the after-build runner directly on the
rkanoid fixture with `frames=20` and `audio-cycles=5616640`, then compares the
result's `raw_video.sha256` and `audio.artifact.sha256` to the pinned
before-runner digests `phase70_video_sha` and `phase70_pcm_sha` in
`tests/gates/homebrew_rkanoid.cmake`. Those two digests duplicate the rkanoid
before row in `70-PROOF.json`/`70-PROOF.md`, so a re-capture must update both.
The `phase70_proof.py check` subcommand remains available for an ad-hoc
pinned-hash check but is not wired into this stage.

### Generated HALT loop and its limitation

The HALT loop is a project-authored, build-local fixture generated by
`make_halt_loop_image` in `tests/fixtures/instruction_image.c`. It sets DISPCNT
mode 3 plus BG2, writes a VRAM pattern, enables the VBlank IRQ and IME, runs
`swi Halt`, acknowledges IF with a halfword `STRH` so the write-1-to-clear VBlank
bit is actually set, and loops. The halfword acknowledgement lets the guest
halt again every frame instead of busy-spinning after the first VBlank. The
fixture is regenerated as `owned-halt-loop.gba` under the build tree and
admitted through the existing generated-fixture path.

The earlier private HALT ROM stays local-only and is not a deliverable; it is
screen-off and cannot produce a video hash. The generated screen-on loop is the
tracked fixture used by the proof.

The in-process `cpu.direct_path` differential runs the generated HALT loop
without HLE services, so it compares only the loop's pre-SWI units. The runner
with `profiles/agb-hle.json` covers the HALT path end to end: the guest halts
and wakes on every VBlank; without that profile the runner stops `no-bios-swi`
before the loop.

### In-process controls

`cpu.direct_path` compares the direct path against the forced preview path unit
by unit, including the machine checkpoint, the run result, trace records, and
PCM. Phase 70 adds a stale-quote control (a deliberately reused quote must be
caught) and the SPD-02 seeded per-unit difference control (the identical-hash
comparison must fail on the seeded difference while the clean run passes). Both
run in the `ci` and `asan` lanes.

### ABBA speed characterization

`tests/gates/phase70_measure.py compare` runs the before and after runners in
six paired same-session ABBA pairs on the development Mac arm64: 600 frames on
`rkanoid-fast-smoke` and 1800 frames on `owned-halt-loop`, with no capture. The
HALT-loop spec carries `cycles=505612798`, two cycles before the 1800-frame
boundary, so the true HALT wait leaves the final frame complete and the receipt
records an observable `frame_epoch`. The gate requires identical guest work
across every sample, enforces the ABBA order and the pinned fixture digests, and
writes the validated `gamebloke.phase70-speed/3` receipt `70-SPEED.json`. The
record is `70-SPEED.md`.

Both Phase 70 receipts are schema `/3`. Each records `binding.before_build` and
`binding.after_build` (build type, compiler id and version, C flags, release
flags), a per-fixture `profile_binding` (profile path, the profile file's id and
version, its contract version when the file declares one, and the BIOS
provider), and a per-fixture `fast_path` (`cpu_path` and the profile's HLE
services). A receipt missing any of those bindings or a `/2` receipt is refused;
the before and after build bindings must agree with each other and be non-empty,
and the profile and fast-path bindings are checked against the tracked profile.
Both `compare` subcommands require `--before-build-dir` and
`--after-build-dir` so the build identity is read from each build tree's
`CMakeCache.txt`.

Wall time is reported and never gates. The receipt carries no threshold and no
speed verdict, and it makes no real-time, audio-quality, presentation, or
compatibility claim. It is characterization only, and arm64 and x86_64 numbers
are never pooled. A favorable delta is not the behavior proof; `70-PROOF.md` is.

```sh
python3 -B tests/gates/phase70_measure.py validate \
  --receipt 70-SPEED.json
```

## Instruction gate and CI feedback (Phase 71)

Phase 71 makes speed regressions deterministic: a fixed-window guest-instruction
ceiling replaces wall time as the verdict, benchmark receipts carry the build,
profile, and fast-path settings that produced them, and CI surfaces its stage
times and skip reasons. Wall time is reported and never gates.

### Instruction gate (GATE-01)

`tests/gates/phase71_instructions.py check` runs the bundled
`rkanoid-fast-smoke` fixture (sha256
`b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`) for
exactly 20 frames and compares `time.instructions` with an absolute ceiling. The
window is pinned because the per-frame average is window-dependent: boot and
init work amortize differently at 10, 20, 30, and 40 frames. The gate is
anchored to the Phase 70 completion revision `75e3d756`, where the measured
value is 625,567 instructions. The documented 2 percent margin yields the
638,078 ceiling (`625,567 * 102 // 100`).

The gate runs as `homebrew.rkanoid.phase71-instructions` in the
`diagnostics-arm` lane that already builds the ARM fixture. A clean run reports
625,567 instructions and a report-only `wall_ms`. A test-only
100,000-instruction seed is refused with `instruction-ceiling-exceeded`, so the
failure path is proven on a known input while the clean run stays under the
ceiling. The verdict helper takes only the effective instruction total, so wall
time is structurally incapable of changing the result.

### Receipt bindings (GATE-02)

Both Phase 70 receipts are schema `/3`. `binding.before_build` and
`binding.after_build` record the build type, compiler id and version, C flags,
and release flags read from each build tree's `CMakeCache.txt`. Each fixture row
records a `profile_binding` (profile path, the profile file's id, version,
contract version when declared, and BIOS provider) and a `fast_path` (`cpu_path`
and the profile's HLE services). The validators refuse a `/2` receipt and a
missing binding; the before and after build bindings must agree with each other
and be non-empty, and the profile and fast-path bindings are checked against the
tracked profile, so a receipt names one build configuration and one documented
profile.

### CI feedback (CI-01)

The changed-path classifier treats exactly `.planning/`, `README.md`, and
`docs/releasing.md` as notes-only and skips the heavy lanes only for that set;
every other docs path stays heavy because tests read most of `docs/`. The
`diagnostics-arm` lane records `fixture_prepare` from the `gbl_fixture_indexes`
target and `diagnostics_execute` from the JUnit testcase time, and prints both
in its timing line; a missing or non-numeric time is refused rather than
recorded as zero. The `ci` and `asan` post steps keep the existing
`inventory: expected N, ran M, skipped K (allowed J)` summary and add an
allowed-skip reason breakdown. A retention guard proves every `ci`-skipped
diagnostics test still appears in a diagnostics inventory.

### Wording corrections (DOC-01)

The tracked wording is corrected in `docs/retroarch-first-use.md`, `README.md`,
`.github/workflows/release.yml`, and `docs/releasing.md`: the managed-Mac launch
denial is scoped, the Phase 68 Deck checkpoint exercise is stated for one scene,
one setup, and one build with its recovered-results limit, the v19.0 speed
target and instruction gate replace the old no-target wording, and the release
re-run behavior is documented as replacing assets with a different checkpoint
identity. `tests/gates/test_phase71_wording.py` refuses every removed sentence
and requires every corrected one. The next release carries the corrections; no
release was cut in this phase.

## Deck qualification kit and Deck result (Phase 72)

Phase 72 checks the v19.0 finish line on the Steam Deck. The kit is one
standard-library-only script, `scripts/deck-qualification.py`, plus the tracked
record `72-DECK.md`. The deck path imports no repository module and reads no
profile file; the embedded agb-hle binding is asserted against
`profiles/agb-hle.json` by the repository suite.

### Kit (DECK-01)

`self-check` validates the runner, the pinned fixture digest
`b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`, the
profile binding, the build flags, and the pinned Phase 70 20-frame video/PCM
outputs before printing `result: PASS`. `build-core` builds the module through
the pinned `linux/amd64` lane; `package` produces the six-entry allowlist
(script, x86-64 core, `.gba` fixture, two renamed notices, `SHA256SUMS`).
`deck` launches the package from its own directory, requires a loopback command
interface before sending input, sends Start/A/Right over Remote RetroPad, and
prints one summary block. `validate-result` parses that block in the fixed field
order, recomputes `fps_milli`, `guest_fps`, and `realtime_ratio` from `frames`
and `wall_ns`, binds the kit, core, and fixture digests to `SHA256SUMS` and the
pinned fixture digest, enforces the audio-status rules, and applies the total
finish-line decision. `record-result` writes the returned block between the
record's fences without changing a byte. The hermetic suite
(`tests/gates/test_deck_qualification.py`) covers the pass and refusal paths,
the package allowlist, the package-alone stub launch, every rehearsal
finish-line and audio-status case, the result validator, and the verbatim
writer.

### Deck session (DECK-02)

One Deck desktop session was run by Deck QA on 2026-12-19 and returned one
summary block, recorded verbatim in `72-DECK.md`. SteamOS 6.11 (Jupiter),
RetroArch Flatpak 1.22.2, the packaged core version
`0.3.0+gc3e419b5c42e.sae58d2ec32d1`, 608 frames in 21.47 s:

- `guest_fps` 28.316, `realtime_ratio` 0.474
- `audio_status` available, `audio_underrun_likely` 260,
  `audio_occupancy_min` 0
- `finish_line_met` **no** against the owner-approved 59.73 guest FPS with no
  reported underrun

No retry was run. This is the recorded shortfall, not an open handoff.

### Headless headroom (DECK-03, deferred)

The `headless` and `validate-headroom` paths are implemented and covered: the
replay runs three fresh processes against the pinned fixture with the canonical
cycle-based input script, requires every run to agree on the guest-work
counters, recomputes the statistics from the samples, and keeps `threshold` and
`speed_verdict` null. The real three-run measurement was **not run**: the
development Mac was not otherwise-idle (load average about 13.6 from
other-session CPU processes), so guest FPS under that load would be false
evidence. DECK-03 is deferred with the load condition and the exact resume
command in `72-HEADROOM-DEFERRED.md`; no headless receipt or record exists and
none is claimed.

### Host record and idle refusal (Phase 74, KIT-03)

The kit measures the host before launch and records it in every mode. The
record carries `psi_cpu_some_avg10`, `load_norm_min`, `load_norm_median`,
`load_norm_max`, `load_norm_spread`, `kit_cpu_wall`, `session_mode`,
`power_source`, `refresh_hz`, `host_os_id`, `host_os_version`,
`kernel_release`, `flatpak_ref`, and `flatpak_commit`, plus `audio_latency`.

- PSI comes from `/proc/pressure/cpu` `some avg10`, printed to two decimals. A
  missing file, a missing `some` line, or a malformed value is recorded as
  `unavailable`, never as zero pressure.
- Load is five retained normalized samples (load1 divided by the CPU count) at
  one-second intervals, after discarding a warm-up sample; min, median, max,
  and spread are printed to three decimals.
- `kit_cpu_wall` is the kit process's `ru_utime + ru_stime` delta over the
  monotonic wall delta, printed to three decimals.
- `session_mode` is `gaming`, `desktop`, or `unknown`; `power_source` is `ac`,
  `battery`, or `unknown`; `refresh_hz` is the RetroArch monitor line or
  `unavailable`.
- `host_os_id` and `host_os_version` come from `/run/host/os-release`, and
  `kernel_release` from `platform.release()`. The Flatpak runtime's
  `/etc/os-release` is not the host OS.
- `steamos_version` is replaced by `host_os_id`, `host_os_version`, and
  `kernel_release`; archived Phase 72 blocks no longer validate against the new
  field order.

The pre-declared idle threshold is normalized load at most 1.0, PSI at most 5%
or `unavailable`, and CPU/wall at most 0.25. The comparison uses the raw sample,
not the printed string, so a value above a threshold cannot pass by rounding. A
qualification run that fails any threshold is refused as
`unmeasured-host-contended` with the recorded samples and no result line; a
control run records the host block but does not gate. This phase's proof is
hermetic; the Deck run belongs to Phase 78.

### Build recipe and clean-checkout rebuild (Phase 74, KIT-04)

The tracked `contracts/build-recipe.txt` is a durable claim about one build. It
is written by `scripts/write-build-recipe.py` and verified by
`deck-qualification.py verify-recipe`. The recipe records, in this fixed order:
`recipe_domain=gamebloke-build-recipe-1`, `source_revision`, `source_state`,
`dirty_diff_sha256`, `host_class`, `build_type`, `compiler_id`,
`compiler_version`, `c_flags`, `c_flags_release`, `image_index_digest`,
`kit_sha256`, `build_id`, and `rebuild_command`.

- The writer refuses `source-state-dirty` when `git status --porcelain` is
  non-empty, so the tracked recipe can only describe a clean tree. Because the
  writer refuses a dirty tree, `dirty_diff_sha256` is always `null`; the key is
  kept for schema completeness and a non-null value is unrepresentable.
- `image_index_digest` is read from the one operational source,
  `scripts/linux-lane.sh`, and is recorded as `sha256:<64 lowercase hex>`. The
  recipe is not a second copy of the pinned image.
- `kit_sha256` is the SHA-256 of `scripts/deck-qualification.py`; `verify-recipe`
  compares it with the blob at `source_revision`, not the working tree.
- `build_id` is the source-only build identity, `<version>+g<revision>.s<source
  fingerprint>`. It covers only the version and the tracked source files, so a
  Linux container build at the same revision reproduces it; the compiler, CMake
  version, build type, and flags are deliberately excluded. The writer reads it
  from `generated/libretro-source-build-id.txt` in the configure output and
  refuses `recipe-build-id-stale` when the embedded 12-hex revision is not a
  prefix of `source_revision`, so a recipe can only record a build id produced
  by a configure at the recorded revision. The built module's
  `library_version` is compiler-specific and is only a sanity check on the
  native build host.
- The manifest `build_id` is the source-only identity and is hashed into
  `workload_id`; the running core's compiler-specific `library_version` is
  recorded beside `workload_id` in a summary block, never inside the identity
  hash. The kit binds a session or block to the manifest by requiring the
  embedded source revision to match, so a different revision refuses
  `build-id-mismatch` while a different compiler fingerprint suffix is accepted
  and recorded.
- `host_class` is `platform.system().lower() + "-" + platform.machine()`. It
  lives in the recipe, never in the manifest or `workload_id`.

`verify-recipe` refuses a malformed recipe, a wrong key order, a wrong domain, a
dirty recipe, a missing or short revision, a stale image digest, a stale kit
hash, a stale build id, a non-canonical or empty rebuild command, and a recipe
`build_id` that differs from the manifest `build_id`.

The clean-checkout proof is `tests/gates/rebuild_proof.py`. It checks out
`source_revision` in a temporary worktree, configures and builds the module and
runner, regenerates the 20-frame fixture from the tracked lock and patch with
`STAGE=phase70-proof`, and compares the video and PCM hashes to the pinned
Phase 70 values. It compares the rebuilt source-only build identity
unconditionally, because that identity is host-independent; a missing ARM
toolchain is a visible `toolchain-unavailable` skip, never a silent pass. No
committed `.so` or `.gba` and no gitignored package is required.

### Claim ceiling (Phase 72)

The results describe one scripted session, one fixture, one build, and one
Deck. The input is scripted, not a physical button press. They make no claim
about commercial titles, x86_64 behavior independent of the Deck, subjective
playability, or any speed threshold; the Deck and arm64 numbers are never
pooled.

## Libretro session report

Subject: the built `gamebloke_libretro` module, driven by the headless consumer
`tests/libretro_session.c`, running the patched Arkanoid fixture
(`rkanoid-fast-smoke`) on one host with the BIOS-none profile. The consumer calls
`retro_run` a fixed number of times and records what crosses the Libretro
callback boundary. The validator reuses the Phase 40 sample classifier through
run-index sampling: the Libretro boundary never exposes master cycles, so run
`k` stands for oracle epoch `k-1`.

This is not a playability, audible-output, or RetroArch frontend-qualification claim.

### Report shape

The consumer prints one JSON object (schema `gamebloke.libretro-session/1`) with
nested `build`, `fixture`, `profile`, `schedule`, `deterministic` and
`observation` sections. The `deterministic` object holds everything that must
repeat byte for byte; the `observation` object holds the one host-clock section
(wall time, core time, duty and ratio). Replay equality compares only the
deterministic object, so differing wall-clock values never break it.

### Counters

- `frames_delivered` counts every video callback, NULL callbacks included.
  `video_null_callbacks` counts the NULL ones. `video_hash_duplicates` counts
  consecutive identical frame hashes; duplicates are expected during the static
  menu and are never gated.
- `guest_cycles_derived` is derived, not read from the machine: the first run is
  a short frame of 197120 cycles and every later run is 280896, so
  `197120 + (frames_delivered - 1) x 280896`. It is flagged derived in the report.
- Audio. `produced_derived` is derived from the guest cycles by the frame count
  alone (one audio frame per 512 guest cycles, 32768 Hz against 16777216 cycles
  per second), flagged derived. The validator recomputes it and requires
  `consumed + queued_end` to be within 2 frames of it. A shortfall beyond that
  tolerance means the core dropped frames and is reported as
  `audio-queue-overrun`; an excess is `audio-counters-inconsistent`. The
  overrun and underrun counters are consumer-defined lower bounds: a push core
  has no underrun concept, so the consumer counts only what it can observe.
- `video_frame_ok` observes frame delivery (a video callback with no ERROR log,
  mapped to the oracle capture state 2 or 0). It does not observe per-run
  capture completeness: when capture is incomplete the adapter delivers stale
  pixels, which this field cannot tell apart. Per-run capture completeness is
  therefore not observed, and the PPU state itself is not read.
- `SYSTEM_RAM` is exported through `retro_get_memory_data` as IWRAM only
  (32768 bytes), and only while a game is loaded; before load it is NULL.
  `SAVE_RAM` is unchanged.

### The one host-clock rule

`core_duty_permille` must be at or above 500. It compares two spans of the same
report (time spent inside `retro_run` over wall time), so it does not depend on
host speed. It detects a consumer that starved the core; it says nothing about
whether the core is fast enough. `ratio_ppm` (guest time over wall time, in
parts per million) is recorded and never thresholded: no rule reads it.

### Scripted play

The primary scenario is a scripted play run of the fixture, not a Start-only
press. The consumer holds Start at run 5 for three runs (the consumer default),
then A at run 8 and Right at run 10 for two runs each. Every press lands inside
the judged runs 4-11. The run reaches IN_GAME at run 5 and stays there through
run 11, and a fresh process replays it byte-identically.

Two controls tell the play run apart from other runs:

- Silent control: no input at all. The guest stays in MENU and the oracle fails
  `no-transition-observed`.
- Movement control: Start and A but no Right. It reaches IN_GAME, and the
  SHA-256 of its judged frame hashes (runs 4-11) differs from the play run's,
  so the check distinguishes movement with Right from movement without it.

The consumer also captures the core's `Gamebloke telemetry` lines. The report
carries the window count, the session count, the session frame count, the
session wall span and the audio status. When the consumer accepts the
audio-buffer-status callback, the session line says `available` with a measured
underrun count and occupancy minimum; a refused callback says `unavailable`
with `null` values, never a zero underrun. The gate runs the play schedule once
more with the callback refused and requires that honest `unavailable` report.

This script exercises the menu-to-game transition, one action press and one
directional press. It does not exercise level completion, scoring, audio
content, long play, any other title, or a frontend's pacing or presentation.

### Controls

Each control must fail for its own stable reason on the real image:

| Control | Mutation | Expected reason |
| ------- | -------- | --------------- |
| stalled | no Start press | `no-transition-observed` |
| early-press | Start pressed before the menu accepts it | `no-transition-observed` |
| throttled | consumer sleeps in proportion to core time (`--throttle-k`) | `core-duty-low` |
| sink-starved | audio sink accepts nothing (`--sink-accept none`) | `audio-queue-overrun` |
| corrupted image | one image byte changed | refused, `image-sha-mismatch` |

An offline twin, `tests/gates/libretro_session_controls.cmake`, needs only
`-DSRC` and proves every validator rule can fail on a one-field mutation of a
synthetic report.

### Running it locally

The two tests live in the diagnostics ARM group and are admitted only in the
Release configuration:

```sh
cmake --workflow --preset diagnostics-arm
ctest --test-dir build/diagnostics-arm -R 'homebrew.rkanoid.libretro-session'
cmake -DSRC="$PWD" -P tests/gates/libretro_session_controls.cmake
```

### Characterization (one local run, not a threshold)

One local run on the development host (Apple Silicon macOS, Release build of the
Arkanoid fixture, 11 runs): `ratio_ppm` was about 98559 to 102696 across runs
(about 0.10 times real time for this fixture, core build and host),
`core_duty_permille` 999, and the audio identity was exact (offered, consumed
and produced 5871, delta 0). The gate takes about 26 seconds of wall time end to
end, most of it the negatives stage. These numbers describe that one run only;
they are not a bound for any other host, build or profile.

### What the report does not establish

It does not establish playability, audible output, correct audio content, how
RetroArch or any other frontend paces or presents frames, per-run capture
completeness, or compatibility beyond this fixture and profile.

## HLE Libretro session report

Subject: the built `gamebloke_libretro` module, driven by the headless consumer
`tests/libretro_hle_session.c`, running owned synthetic fixtures
(`owned-hle-cpuset.gba`, `owned-hle-input.gba`,
`owned-hle-input-disabled.gba`, `owned-hle-frame-stop.gba`, and
`owned-arm-swi.gba`) on one host with one build. The consumer supplies a real
frontend environment, drives the module through load, run, and an optional
reset, and records what crosses the Libretro callback boundary.

This is not a playability, audible-output, or RetroArch frontend-qualification claim.

### Core option and install seam

The adapter registers the `gamebloke_hle` option with the values `none` (the
default) and `agb-hle`. It queries
`RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION` and registers through
`RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2` when the frontend reports version 2 or
later; a v0 frontend registers through `RETRO_ENVIRONMENT_SET_VARIABLES`, and
the report records the registration kind as `v0` or `v2`.

`retro_load_game` reads the option after the ROM load and installs the selected
mask: `none` installs mask `0x00000000` and applies no boot state, while
`agb-hle` installs the full project service mask and applies the
project-selected boot state. Any other non-empty value refuses the load with the
fixed text `Gamebloke refused load: gamebloke_hle value is not none or agb-hle.`
`retro_reset` re-applies the cached mask and boot state from the cached
selection, and the guest runs to a second PASS after the reset.

### Freshness and the capture epoch

`capture_epoch` is the published-capture count: it advances once for each
complete 160-row frame publish and is zero on fresh or reset state. The adapter
records the epoch before each `retro_run` and publishes a `frame-observation`
marker after it. A run is fresh only under the exact rule

```text
end_epoch > start_epoch && capture_state == VALID && captured_rows == 160
```

A video callback is not sufficient evidence of freshness: the adapter delivers
pixels on every run, and when capture is incomplete it delivers the previous
pixels. The separate `frame_epoch` field is also not sufficient, because it
tracks publish activity rather than the per-run capture epoch that this rule
compares. The `mask0` and `stale` scenarios therefore report non-fresh runs from
a named run onward, and the judge reads only the marker, never a video callback.
The `epoch` scenario exercises the epoch clause directly: `owned-hle-frame-stop.gba`
publishes complete frames while it runs, then stops on the no-BIOS path, so the
stopped runs retain `capture_state=VALID` and `captured_rows=160` with an
unchanged epoch but must not be fresh. Dropping the `end_epoch > start_epoch`
clause makes those retained runs fresh and fails the gate.

### Report shape and counters

The consumer prints one JSON object with schema
`gamebloke.libretro-hle-session/1`. The `build`, `fixture`, and `core_option`
sections describe the module, the fixture image, and the registered option. The
`load` section records `accepted` and the refusal text. The `hle` section
records the installed `mask`, the `boot_state`, and whether the adapter's
`hle-option` marker was seen. Each `runs` entry carries `epoch_start`,
`epoch_end`, `capture_state`, `captured_rows`, `fresh`, and the final frame
`frame_sha256`. The `reset` section records whether the reset happened, the
reset marker, the re-applied mask and boot state, and the post-reset PASS. The
`mailbox` section reads the guest mailbox from `RETRO_MEMORY_SYSTEM_RAM` and
reports its magic, version, state, case, raw `keyinput`, and `boot_sp_usr`. The
`memory` section reports the SYSTEM_RAM and SAVE_RAM sizes; the owned fixtures
present no save RAM.

### Owned input proof

`owned-hle-input.gba` writes the raw active-low KEYINPUT halfword to the
mailbox and draws a marker that changes while A is held.
`owned-hle-input-disabled.gba` writes the same raw key but always draws neutral.
The gate compares the enabled no-input and held runs: the raw KEYINPUT word and
the final frame hash must both change. It also compares the input-disabled runs:
the raw KEYINPUT word still changes, but the final frame hash must not. This is
a guest-visible response to a held input on an owned synthetic fixture; it is
not a statement about any other content.

### Controls

`hle.libretro-session` runs the scenarios `hle-pass`, `hle-reset`, `mask0`,
`invalid-option`, `fallback-v0`, `input-none`, `input-held`,
`input-disabled-none`, `input-disabled-held`, `boot-sp`, `stale`, and `epoch`.
Each
negative report mutation must fail with its own stable judge reason. The offline
twin `hle.libretro-session-controls` needs only `-DSRC`, mutates one field per
judge rule, and proves every rule can fail on synthetic input.

### Running it locally

```sh
cmake --preset ci
cmake --build build/ci
ctest --test-dir build/ci -R '^hle\.libretro-session' --output-on-failure
```

The session gate carries labels `gate hle integration libretro` and the controls
twin carries `control hle libretro`; both are in the ci lane.

### What the report does not establish

It does not establish presentation, playability, audible output, real-time
speed, or frontend qualification. Presentation and playability remain
`blocking-human`. This section makes no compatibility, accuracy, real-time,
presentation, or Nintendo BIOS equivalence claim.

## Libfuturo RGB24 prototype

Subject: the local prototype `examples/libfuturo-adapter`, a thin driver that
reads the archived Phase 21 BIOS-free diagnostic
(`phase21-diagnostic.gba`), advances it through the installed
`GameblokeCoreApi` package, and converts one complete BGR555LE frame to the
libfuturo RGB24 geometry with the pure function `gbl_rgb24_from_bgr555`. The
prototype restores and reads the Phase 21 archive; it does not link libfuturo,
vendor its header, declare a GBA profile, or file an extension request.

This is a format-fit proof for one diagnostic on one host, not an adoption or
frontend claim.

### Report shape

The local driver prints one line, `libfuturo-adapter: pass`, after checking the
archived literals. The pure conversion is separately covered by
`libfuturo.rgb24`, an owned-synthetic known-answer test in the ci and asan
lanes. Raw diagnostic bytes and receipts stay in ignored local storage; the
restored archive is tracked planning text.

### Counters

- Source frame: 76,800 bytes of BGR555LE at source stride 480, read as one
  complete frame; the four caller tail bytes past 76,800 stay unchanged.
- Destination frame: RGB24 at stride 720 and extent 115,200 bytes, three bytes
  per pixel in red, green, blue order.
- Row 1 at source byte 480 is `1f 00 e0 03 00 00`; the converted row 1 at
  destination byte 720 is `ff 00 00 00 ff 00 00 00 00`.
- The mid-value vector `0x0010` maps to `84 00 00`.
- The guest terminal is 197,285 cycles and 17,957 retired instructions for the
  archived diagnostic; these identify the frame, not a speed measure.

### Controls

`libfuturo.rgb24` is owned-synthetic: it pins the five-bit expansion for each
channel, the row-1 pixels, the 115,200-byte extent at stride 720, and the
unchanged byte at offset 115,200 when capacity allows. It also refuses a short
source or short capacity by writing nothing and setting the destination extent
to zero. The vectors carry their provenance in the test header; no external
fixture is read.

### Running it locally

The archive preflight and the driver are local-only:

```sh
# Build and install the public package into build/lib/cmake/gamebloke.
cmake --preset ci
cmake --build build/ci --target gamebloke_core
cmake --install build/ci --prefix build --component GameblokeCoreApi

# Generate the local diagnostic; the script also runs the archive preflight
# and prints `phase21-archive: references verified`.
sh scripts/check-installed-consumer.sh

# Configure, build and run the adapter against the installed prefix.
cmake -S examples/libfuturo-adapter -B build/libfuturo-adapter \
  -Dgamebloke_DIR="$PWD/build/lib/cmake/gamebloke"
cmake --build build/libfuturo-adapter
./build/libfuturo-adapter/gamebloke-libfuturo-adapter \
  build/phase21-local/fixture/phase21-diagnostic.gba

# The owned conversion test runs in the build/ci tree configured above.
ctest --test-dir build/ci -R '^libfuturo\.rgb24$' --output-on-failure
```

`--archive-preflight` alone only verifies the archived references and exits; it
neither installs the package nor generates the fixture. The driver configures
against an installed package prefix and links `gamebloke::api`; it reads only
the local diagnostic.

### What the report does not establish

It does not establish an integration with libfuturo, a GBA profile, an
extension-request filing, presentation, or behavior beyond this one diagnostic
and this one host. There is no Nintendo BIOS equivalence, compatibility,
accuracy, playability, real-time behavior, or presentation claim.

## When the core runs slower than real time

This section is read from `adapters/libretro/gamebloke_libretro.c`. This is not a playability, audible-output, or RetroArch frontend-qualification claim.

- Each `retro_run` advances guest time by exactly one frame regardless of how
  long it took. The first run is a short frame of 197120 cycles; later runs are
  280896.
- The core has no internal pacing, no wall clock, no frame skipping, no
  catch-up and no sleeping. A core slower than real time simply runs in slow
  motion relative to the wall clock; the frontend owns pacing.
- Video is one callback per `retro_run`. A NULL duplicate callback is issued only
  after a terminal guest stop, when a frame already exists and the frontend
  permits duplicate frames.
- Audio is captured at 32768 Hz into an 8192-frame audio queue. The whole queue is
  offered to the frontend's batch callback on every run; frames the frontend
  does not consume stay queued. When the queue is full the oldest frame is
  dropped and one warning is logged.
- The core never pads silence, resamples or stretches audio. A frontend that
  needs audio faster than a slow core produces must handle its own shortage.

Measured against that behavior (one local run on the development host, Apple
Silicon macOS, Release build, BIOS-none, patched Arkanoid fixture; never a
threshold): the passing run measured `ratio_ppm` about 98559 to 102696, so the
core ran at roughly 0.10 times real time while still delivering one video
callback per run and an exact audio identity (delta 0, no overrun). The
sink-starved control, whose sink accepts nothing, saturated the queue at 8192
frames with consumed 0, an identity delta of 1519 frames, 3 overrun runs and the
overrun warning seen, over 18 runs. The throttled control measured
`core_duty_permille` 248 against a passing run near 999.

The session report is evidence at the Libretro consumer callback boundary. It is
not evidence of how RetroArch paces, presents or plays audio. RetroArch
qualification remains the separate `blocking-human` gate described in the
RetroArch first-use guide.

## Core telemetry

This section is read from `adapters/libretro/gamebloke_libretro.c`.

The core writes one `Gamebloke telemetry` line every 300 completed `retro_run`
calls and one session line at Close Content or a named stop. The claim ceiling
is the Libretro callback boundary on one host: the counts are guest frames and
host wall spans measured at that boundary, and the line makes no presentation,
real-time, audio-quality, frontend or hardware claim. It does not prove audible
output, frontend pacing, or a frame rate on any other host.

The method reads `CLOCK_MONOTONIC` once per window boundary, once at a restart
(load, reset, unserialize) and once at the session close. No ordinary
`retro_run` reads the clock; it only increments counters. The window span
therefore includes any frontend time between calls and is not a pure
`retro_run` timer. `run_mean_ns` and `fps_milli` are recomputed from the span
and the frame count, and a zero span or zero frames reports zero.

The audio status is one of three states. `available` means the frontend
offered `RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK` and called it with
an active buffer; `inactive` means it was registered but never active;
`unavailable` means it was never offered. Only `available` reports a measured
underrun count and occupancy minimum; the other two print `null`, because an
unavailable callback is not a zero underrun count. Batch shortfall and
core-side queue drops are separate counters and are never reported as
underruns.

The session line also reports the seven observed binding fields, in the fixed
order `build_id`, `rom_sha256`, `hle_mask`, `run_nonce`, `guest_cycles`,
`guest_instructions`, and `semantic_digest`, between `qualification` and
`audio_sink`. `build_id` is the module's deterministic `library_version`;
`rom_sha256` is the SHA-256 of the exact loaded cartridge bytes, computed for
every session including `gamebloke_hle=none`; `hle_mask` is the active mask as
a decimal integer; `run_nonce` is the 32-lowercase-hex value the kit passed in
`GAMEBLOKE_RUN_NONCE`, or `null` when absent or malformed; `guest_cycles` and
`guest_instructions` are cumulative since load or reset; and `semantic_digest`
is a SHA-256 with the `gamebloke-semantic-1` domain over the pinned
guest-visible field list. The semantic digest excludes ROM bytes and
`video_frame` and deliberately diverges from the test-only
`gbl_test_canonical_digest`, which has no domain and includes both. A
three-cycle control proves the digest is identical for two runs at the same
frame count and different for a different frame count.

The kit summary block is the `schema=2` record: the core session line supplies
the observed inputs and the kit appends the host-independent `workload_id`
computed from the tracked manifest. The session line cannot compute
`workload_id` because the core does not read the manifest. The kit refuses a
session whose `build_id`, `rom_sha256`, `hle_mask`, `run_nonce`, guest-work
counters, or semantic digest disagree with the expected value, with a named
code and no result line.

The line does not show audible output, frontend pacing, presentation, or a
frame rate on another host. It counts guest frames and host spans at the
Libretro callback boundary.

## Audio evidence controls

KIT-07 requires a non-silent control whose PCM digest varies, a positive
control where the underrun counter fires, and a null-audio negative control.
Audio continuity is never inferred from a silent fixture.

| Control | Test | Lane | What it proves |
|---------|------|------|----------------|
| Non-silent PCM digest | `libretro.frontend.audio` | `local-libretro` | The captured PCM is non-silent; its 64-bit FNV-1a digest is nonzero, stable across a recomputation of the same run, and different for a different frame count; a null-audio run yields a different digest. |
| Positive underrun | `libretro.audio-status.available` | `ci` | The session line reports `available` with `audio_underrun_likely` 1 and `audio_occupancy_min` 10 when the frontend reports a low buffer. |
| Null-audio negative (inactive) | `libretro.audio-status.inactive` | `ci` | A registered but never-active status reports `inactive` with `null` underrun and occupancy. |
| Null-audio negative (unavailable) | `libretro.audio-status.unavailable` | `ci` | An unoffered status reports `unavailable` with `null` underrun and occupancy. |

The non-silent fixture is `libretro-audio-diagnostic`, whose manifest marks it
`permitted_use: ["local-only"]`. It must not be registered in public CI, and
its generated image is never committed. The PCM digest is a test-only FNV-1a
over the captured left/right samples, distinct from the production runner's
SHA-256 artifact digest. These controls prove callback-boundary sample identity
and status reporting; they do not establish audible quality, presentation, or
frontend pacing.

## Golden Sun stop attribution

Phase 44 attributes the first stop of one owner-supplied Golden Sun file under
the Gamebloke core without a BIOS. It reports where the core stopped. It does
not report why the game stops there.

### Stop attribution claim ceiling

The claim is exactly this sentence, enforced by the record validator and by the
docs tests: this run only, one local file named in the owner authorization,
profile agb direct-start BIOS none rom-only, one Linux container build; the stop
and trace say where the Gamebloke core stopped and make no compatibility,
accuracy, playability or presentation claim

The stop names where the Gamebloke core stopped without a BIOS. It is not a
compatibility, accuracy or presentation statement. Valid-frame status is the
Gamebloke capture contract and is not what a viewer would see. Presentation was
not observed, and the owner's black screen is an owner observation, not a
measurement. Save-device access is reported only as none observed up to the
first stop or trace record N, and that never shows the game lacks a save
device.

### Stop attribution method

The run is local only. It uses one named owner file under the existing owner
authorization, the BIOS-none agb direct-start profile, no BIOS and no save
file. The core runs in a Linux container with a read-only root, no network, one
read-only single-file mount and a memory-only scratch directory. Save denial was
proven on a decoy file by controls before the owner file was mounted, and the
owner accepted that arrangement on 2026-12-06. There are three bounded attempts
(no trace, exception trace, then bus plus DMA plus exception trace); a read-only
driver would be added only when the evidence required it, and it was not
required. Raw evidence stays in ignored private storage. The task image and
containers were removed afterwards.

### How to run the stop attribution

All forms use the helper under `tests/gates`. These need Docker and the ignored
private evidence tree, and refuse in a fresh clone with
`private-evidence-missing`:

- `python3 -B tests/gates/phase44_trace.py build`
- `python3 -B tests/gates/phase44_trace.py controls`
- `python3 -B tests/gates/phase44_trace.py run` (and `run --gate-only` to stop
  after the pre-launch gate)
- `python3 -B tests/gates/phase44_trace.py cleanup`

These work on tracked or private files with no Docker:

- `python3 -B tests/gates/phase44_trace.py finalize-observation`
- `python3 -B tests/gates/phase44_trace.py render-record`
- `python3 -B tests/gates/phase44_trace.py validate-record`
- `python3 -B tests/gates/phase44_trace.py render-options`
- `python3 -B tests/gates/phase44_trace.py validate-options`
- `python3 -B tests/gates/phase44_trace.py check-no-code-change`

Exit status 0 is success or a recorded blocked outcome, 2 is a refusal with a
stable code, and 3 means the owner file changed during the run.

### Recorded stop attribution

Copied from the tracked record `44-TRACE.md` (symbols and numbers only):

- outcome: executed, three attempts, controls pass, cleanup image-removed
- loader admission: admitted
- stop_reason: no-bios-swi, 34935 cycles, 265 instructions
- first_stop_kind: swi, ISA thumb, raw comment field 0x0b, instruction address
  0x08006864 (exception-trace)
- valid-frame status: incomplete, frame reason incomplete (capture contract
  values, not what a viewer saw)
- backup-region access: none observed up to the first stop (12118 trace
  records); this does not establish that the game lacks a save device
- build identity: commit 9d4b74e5e457867e3870805d314fd55828a2ce53, base image
  digest sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c,
  binary sha256 3bbd904fe7030ea8082bb0105816043a89badbb45a3488d786822e236f7974be

The decision note `44-G4-OPTIONS.md` is keyed by the outcome class swi-stop. The
G4 choice among its listed options is a pending `blocking-human` owner decision.
No BIOS, HLE or save code was added by this phase, and the 2026-11-30 file
permission does not authorize BIOS support.

### Stop attribution CI scope

Only `gates.phase44.trace.unit` runs in CI. It is hermetic: it uses no Docker,
no private evidence and no speed check, and it validates the tracked record and
note. The real run is local only.
