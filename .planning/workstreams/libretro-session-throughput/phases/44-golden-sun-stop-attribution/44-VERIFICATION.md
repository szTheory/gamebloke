---
phase: 44-golden-sun-stop-attribution
verified: 2026-12-06T12:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - docs/verification.md
  - tests/ci_gates.cmake
  - tests/gates/phase44_container.py
  - tests/gates/phase44_trace.py
  - tests/inventory/ci.txt
  - .planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/44-G4-OPTIONS.md
  - .planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/44-TRACE.md
covered_digest: "v4:sha256:9146be50feb791165af11db6b8150b7dc1c083802bd675cf7aedb09cc4405ae6"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 44: Golden Sun Stop Attribution Verification Report

**Phase Goal:** Attribute the owner's Golden Sun black screen to a named first stop, reported as separate observations, so the owner can make the deferred G4 decision on evidence.
**Status:** passed
**Re-verification:** No, initial verification

G4 (BIOS/HLE choice) is a `blocking-human` owner decision for after the milestone. It is not a gap of this phase. The options note records it as `owner-pending` and decides nothing.

## Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Four separate observations: loader admission, guest stop, valid-frame status, presentation | VERIFIED | 44-TRACE.md has separate rows: admitted; no-bios-swi (cycles 34935, instr 265); frame incomplete (phase10.frame capture contract); presentation not-observed with reason "headless run, no frontend". `validate-record` ok. |
| 2 | First stop and save-device access named, with exact build and profile | VERIFIED | swi, thumb, comment 0x0b, pc 0x08006864; backup_region_access none-observed, scope "up-to-first-stop records=12118"; build_commit, image digests, binary sha256, toolchain, profile agb direct-start bios-none rom-only v16. |
| 3 | Decision note lists options, adds no BIOS/HLE code, no game bytes enter source control | VERIFIED | 44-G4-OPTIONS.md validates (outcome_class swi-stop, decision owner-pending, status blocking-human, gate G4, S1..S4 each with does_not_establish). `check-no-code-change` ok. |
| 4 | Host-enforced save denial established before launch, or blocked | VERIFIED | outcome: executed; 12 controls all pass (decoy-proven mount, sibling .sav/.srm, rootfs, tmp, network, shm denied; parity ARM/Thumb); cleanup image-removed. |

**Score:** 4/4 truths verified.

## Checks Run

| Check | Result |
|-------|--------|
| `phase44_trace.py validate-record --record 44-TRACE.md` | ok (outcome=executed stop_reason=no-bios-swi) |
| `phase44_trace.py validate-options --record ... --options ...` | ok (outcome_class=swi-stop) |
| `phase44_trace.py check-no-code-change --base $(git merge-base HEAD main)` | no-code-change ok |
| Unit modules (from `tests/gates`): test_phase44_trace / test_phase43_profile / test_phase41_measure | 357 / 201 / 94 tests, all OK |
| `sh scripts/hygiene.sh --tree` | ok (1002 files) |
| `sh scripts/check-traps.sh` | ok (42 files) |
| `ctest -R 'gates[.]phase(37\|41\|43\|44)'` in `build/ci` | 7/7 passed, including gates.phase44.trace.unit |

## Rights and Boundaries

- No tracked `.gba`, `.agb`, `.sav`, `.srm` or `.ss*` file, and nothing tracked under `private/`.
- The `bios` path matches (`.planning/research/GBA-BIOS-REPLACEMENTS.md`, `.planning/research/v10-open-gba-compatibility/BIOS-REPLACEMENT-CI-ROUTE.md`, `tests/signatures/bios.sha256`) are existing research notes and a digest file. None changed on this branch, and none contains BIOS bytes.
- `private/phase44-golden-sun` is ignored (`.gitignore:15 /private/`).
- No `gamebloke-golden-sun-*` containers or images remain (`docker ps -a` and `docker images` checked by listing only).
- No home paths in 44-TRACE.md or 44-G4-OPTIONS.md. `rom_sha256` is `omitted`.
- The diff from the merge base with main touches no `src/` path, so there is no BIOS, HLE or save code. The files changed outside `.planning/` are docs, gate tests, container scripts and CI wiring only.

## CI Scope

- Only `gates.phase44.trace.unit` is registered (TIMEOUT 60, one `ci.txt` row, `ROW_AFTER` in test_phase43_profile updated to it).
- No speed threshold, and no workflow or budget edit in the diff.
- The 6 `docs/verification.md` section headings were appended, with no removed lines. They include the exact ceiling sentence ("this run only, one local file ... no compatibility, accuracy, playability or presentation claim").
- `git diff b4efaac..HEAD` over `src`, `.github`, `tests/ci_gates.cmake` and `tests/inventory` is empty. Review fixes touched only the phase44 helper and its tests. The long workflows were not re-run, per instruction.

## Requirements

| Requirement | Status |
|-------------|--------|
| TRACE-01 | SATISFIED |
| TRACE-02 | SATISFIED |
| TRACE-03 | SATISFIED |

## Anti-Patterns

None found (hygiene and traps pass).

## Human Verification

None for this phase. G4 is a post-milestone owner decision (`blocking-human`) and stays visible in 44-G4-OPTIONS.md. The owner's black screen is explicitly recorded as not observed by presentation.

## Gaps Summary

No gaps.

---

_Verified: 2026-12-06_
_Verifier: Claude (gsd-verifier)_
