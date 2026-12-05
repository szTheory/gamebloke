# Phase 38 trust and limits note

## What the receipts are

- Receipts and evidence for Phases 35 to 38 are local files under the gitignored
  `private/` tree. They are digest-bound: each receipt records the hashes of its inputs
  (source rows, patch, driver) and the tracked documents record the receipt hashes.
- The tracked trust anchors are the digests in `36-CANDIDATE.json`,
  `37-COMPARISON.md` and `37-CI-DISPOSITION.md`, plus the landed `src/machine.c` hash
  (`f9b2328a43637850fe838c417d7699035cb9bbf0471074eeb21a43347fb33703`, equal to the
  receipt-bound candidate row). A reader holding only the repository can check those
  digests against files they have; they cannot regenerate the receipts.
- Fresh-clone reproducibility of `private/` evidence is a documented limitation, not a
  fixed defect. The preflight says so in seconds: on a clone without `private/` it
  refuses with `private evidence missing ... local-only`.

## Owner build files and AGENTS.md

- The Phase 35 source supplement is a snapshot of the owner's uncommitted build files at
  Phase 35. A clean checkout would also differ from it on those files. The route
  therefore compares the live owner files with the supplement and refuses on drift.
- `AGENTS.md` alone is live-unchecked. Nothing builds from it, and reconstruction takes
  it from the supplement, where it remains covered by `candidate_rows_sha256`. Its live
  and supplement hashes are recorded in the receipt (`owner_live_unchecked`). A unit test
  guards that the unchecked set is exactly `{AGENTS.md}`, and that `CMakeLists.txt` and
  every other owner file still refuse with `owner-overlay-mismatch`.
- The preflight (`phase37_arm.py preflight`, run first by `scripts/verify-phase37-fast.sh`
  only; not by the CI lane or `ci.yml`) checks that the Phase 35 receipt, the supplement
  manifest, the supplement files and the candidate patch exist, that supplement bytes
  match the manifest, and that live owner build files match the supplement.

## Scope of the performance claim

One host (macOS arm64), one fixture (`rkanoid-fast-smoke`), core/neutral profile. No
hosted claim. PERF-05 stays characterization-only; no speed threshold is enabled.

## Recorded debt (deferred, not planned)

1. CTest and `tests/inventory/ci.txt` wiring of the Python unit tests (touches
   owner-dirty files).
2. A `validate` subcommand for fast, lane and measure-cost receipts.
3. A hosted ARM lane run and hosted cost measurement.
4. Fresh-clone reproducibility of `private/` evidence.
5. Full Phase 37 `VALIDATION.md` and `SECURITY.md`.
