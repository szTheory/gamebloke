---
phase: 48-golden-sun-route-replay-local-private
fixed_at: 2026-12-10T00:43:03Z
review_path: .planning/workstreams/bios-less-service-path/phases/48-golden-sun-route-replay-local-private/48-REVIEW.md
iteration: 1
findings_in_scope: 7
fixed: 7
skipped: 0
status: all_fixed
---

# Phase 48: Code Review Fix Report

**Fixed at:** 2026-12-10T00:43:03Z
**Source review:** `.planning/workstreams/bios-less-service-path/phases/48-golden-sun-route-replay-local-private/48-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 7
- Fixed: 7
- Skipped: 0

The configured `fix_scope` was `critical_warning`, but the caller's focus
explicitly requested the three Info findings (IN-01, IN-02, IN-03) as well, so
all seven findings were applied. The locked decisions, `profiles/agb.json`, the
tracked replay record, and the ignored private evidence were left untouched.

## Fixed Issues

### CR-01: Gate echoes the forbidden ROM digest to public CI logs

**Files modified:** `tests/gates/phase48_replay.py`, `tests/gates/test_phase48_replay.py`
**Commit:** `a5e27f7c`
**Applied fix:** Added a `describe()` helper that quotes a required-value
observation only when it matches no forbidden pattern; a forbidden value prints
as `<redacted>`. `rom_digest` is special-cased to print the key name and "it
must be omitted (expected 'omitted')" without ever echoing the observed value.
Added `test_main_redacts_present_digest_from_stderr`, which runs `main()` on a
record carrying a 64-hex `rom_digest` and asserts the digest substring is absent
from captured stderr.

### WR-01: ci-only registration means the gate never runs on `.planning/`-only PRs

**Files modified:** `tests/ci_gates.cmake`, `tests/inventory/hygiene.txt`
**Commit:** `48750aa0`
**Applied fix:** Moved the `gates.phase48.replay.unit` registration out of the
`if(GBL_LANE STREQUAL "ci")` block into a `ci OR hygiene` block (mirroring the
Phase 45 records gate) and added the sorted inventory row
`gates.phase48.replay.unit gate,records,unit` to `tests/inventory/hygiene.txt`.
The hygiene test preset already selects the `records` label.

Deviation from the review's "ci-only" wording: the review offered either a
dual-lane registration or a documented ci-only exemption plus a separate
always-on content check. The dual-lane registration was chosen because it
strengthens the locked privacy intent directly and reuses the Phase 45 pattern;
a documented exemption would leave digest/BIOS/save/overclaim content unguarded
on exactly the `.planning/`-only change class the gate exists to protect.

### WR-02: Home-path forbidden patterns miss Linux and Windows home paths

**Files modified:** `tests/gates/phase48_replay.py`, `tests/gates/test_phase48_replay.py`
**Commit:** `980f0072`
**Applied fix:** Added `/home/<user>` and `[A-Za-z]:\Users\<user>` patterns and
made the `/Users/` and `/home/` patterns case-insensitive. Added Linux and
Windows home-path negative controls. The control strings are built by
concatenation (e.g. `"/" + "home/owner/rom.gba"`) and the pre-existing `/Users/`
control was converted the same way, because the repo-wide `hygiene.tree` gate
forbids literal home paths in tracked files; this follows the convention already
used by the Phase 43/44 gate tests.

### WR-03: stop_reason/termination are format-checked, not value-pinned

**Files modified:** `tests/gates/phase48_replay.py`, `tests/gates/test_phase48_replay.py`
**Commit:** `f8be3d19`
**Applied fix:** Added `("stop_reason", "no-bios-irq")` and
`("termination", "no-bios-irq")` to `REQUIRED_VALUES` (the existing token-format
check remains as a secondary guard). Added a valid-but-wrong-token control using
`stop_reason: fake-stop`.

### IN-01: 64-hex digest detection evades on split or embedded digests

**Files modified:** `tests/gates/phase48_replay.py`, `tests/gates/test_phase48_replay.py`
**Commit:** `3361ceea`
**Applied fix:** Extracted the digest pattern to `DIGEST_RE` and, when the raw
text does not match, also scans `re.sub(r"\s+", "", text)` so a digest wrapped
across whitespace or a newline is caught. Added a split-digest control
(`<32 hex>\n<32 hex>`).

### IN-02: `next_stop_cycles` check crashes on non-decimal Unicode digits

**Files modified:** `tests/gates/phase48_replay.py`, `tests/gates/test_phase48_replay.py`
**Commit:** `3dd9d7fb`
**Applied fix:** Replaced `str.isdigit()` with `DECIMAL_RE.fullmatch(r"[0-9]+")`,
so a value such as `²` yields a clean "not decimal" finding instead of an
uncaught `ValueError` traceback. Added the Unicode-digit control.

### IN-03: Negative-control coverage gaps

**Files modified:** `tests/gates/test_phase48_replay.py`
**Commit:** `3ca015ab`
**Applied fix:** Added controls for a 64-hex `rom_digest` (in addition to the
existing 40-hex wrong-value control), a `.srm` save filename, the second BIOS
filename pattern (`bios.bin`), `next_stop_pc: not-recorded` acceptance, a
non-UTF-8 file, a repeated header key, and (in CR-01) the stderr-redaction
assertion.

## Verification

- `python3 -B -m unittest test_phase48_replay` (run in the main checkout):
  31 tests, all pass.
- `ctest --preset hygiene -R '^gates\.phase48\.replay\.unit$'`: pass
  (registered and selected in the hygiene lane).
- `ctest --preset ci -R '^gates\.phase48\.replay\.unit$'`: pass.
- `sh scripts/hygiene.sh --dir tests/gates`: clean.
- `workflow.use_worktrees` is `false` in `.planning/config.json`, so all edits,
  commits, and verification ran in the main checkout, not an isolated worktree.
- The full local `ctest --preset hygiene` run fails only on the untracked
  reviewer artifact `48-REVIEW.md` (`hygiene: home-path` at line 84). That file
  is the input review, not a source change from this fixer.

## Pre-commit warning for the orchestrator

`48-REVIEW.md` is currently untracked. It must not be committed as-is:

- Its CR-01 reproduction (around line 51) contains the actual 64-hex ROM
  SHA-256, which the phase's locked rule keeps only in ignored private evidence.
  Committing it would republish the digest and contradict D-04 / threat T-48-01.
- Its WR-02 reproduction (line 84) contains a literal home path, which fails
  `hygiene.tree`.

Redact both values (for example to `<64-hex>` / `<home-path>`) before any commit
of `48-REVIEW.md`, or leave it untracked.

---

_Fixed: 2026-12-10T00:43:03Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
