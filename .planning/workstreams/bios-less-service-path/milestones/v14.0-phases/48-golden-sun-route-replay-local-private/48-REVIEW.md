---
phase: 48-golden-sun-route-replay-local-private
reviewed: 2026-12-10T00:34:21Z
depth: standard
files_reviewed: 5
files_reviewed_list:
  - .planning/workstreams/bios-less-service-path/phases/48-golden-sun-route-replay-local-private/48-REPLAY.md
  - tests/gates/phase48_replay.py
  - tests/gates/test_phase48_replay.py
  - tests/ci_gates.cmake
  - tests/inventory/ci.txt
findings:
  critical: 1
  warning: 3
  info: 3
  total: 7
  necessity: 0
status: issues_found
---

# Phase 48: Code Review Report

**Reviewed:** 2026-12-10T00:34:21Z
**Depth:** standard
**Files Reviewed:** 5
**Status:** issues_found

## Summary

Reviewed the Phase 48 tracked replay record, its hermetic validator and unit tests, and the ci-lane registration/inventory row. The tracked `48-REPLAY.md` is honest and clean: every transcribed field matches the ignored private evidence (`private/phase48-golden-sun/result.json` and `trace.jsonl`, read read-only during review), the ROM and input digests are absent, `build_commit` is an ancestor of the record commit with no source changes between them, and `host`/`toolchain` match the current host. The record's "advanced past 34,935 cycles / next stop `no-bios-irq` at 198,573 cycles / PC `0x08006866`" claim is supported by the trace's later IRQ exception record and makes no playability, compatibility, accuracy, or presentation claim.

The validator and its 19 tests pass. The blocking defect is in the validator's failure path: when a record carries the actual ROM SHA-256 in `rom_digest`, the gate prints that 64-hex digest to stderr, which CI captures in public logs — republishing exactly the value the phase keeps private. Beyond that, the gate is ci-only while the record lives under `.planning/`, so it is skipped on the `.planning/`-only PRs that would edit the record; its home-path patterns miss Linux/Windows paths; and its stop-token check is format-only. No necessity findings (the `not-recorded` branch and the forbidden-pattern set are reachable per the plan's flagged assumption and threat model).

## Critical Issues

### CR-01: Gate echoes the forbidden ROM digest to public CI logs

**File:** `tests/gates/phase48_replay.py:147-150`
**Issue:** The wrong-required-value branch interpolates the observed header value into the finding:

```python
for key, value in REQUIRED_VALUES:
    if key in header and header[key] != value:
        findings.append("%s: %s is %r, expected %r"
                        % (REPLAY_NAME, key, header[key], value))
```

When a record carries the actual ROM SHA-256 in `rom_digest`, the gate prints the full 64-hex digest to stderr. CI captures stderr in public logs, so the gate republishes the ROM digest precisely when it catches it — directly contradicting the phase's locked rule that the ROM SHA-256 stays only in ignored private evidence (D-04, threat T-48-01). Reproduced:

```
phase48-replay: 48-REPLAY.md: rom_digest is '<redacted-64-hex>', expected 'omitted'
phase48-replay: 48-REPLAY.md: forbidden content: a 64-hex digest
```

The forbidden-content finding is safe (it prints only the label); only the wrong-value path leaks. The same path would echo any future sensitive required value.

**Fix:** Never echo the observed value for `rom_digest` (or, more defensively, for any required key). For example:

```python
for key, value in REQUIRED_VALUES:
    if key in header and header[key] != value:
        if key == "rom_digest":
            findings.append("%s: rom_digest is present, expected %r"
                            % (REPLAY_NAME, value))
        else:
            findings.append("%s: %s is %r, expected %r"
                            % (REPLAY_NAME, key, header[key], value))
```

Add a test that runs `main`/`validate` on a record containing a real-looking 64-hex `rom_digest` and asserts the digest substring is absent from stderr (see IN-03).

## Warnings

### WR-01: ci-only registration means the gate never runs on `.planning/`-only PRs

**File:** `tests/ci_gates.cmake:252-259` (registration), `tests/inventory/ci.txt:983` (row)
**Issue:** The tracked record lives under `.planning/`, and the CI classifier marks a PR `heavy=false` when every changed path is under `.planning/` (`.github/workflows/ci.yml:31-34`, `tests/ci/classify_cases.sh:20`), skipping the ci lane. The phase48 gate is registered only inside `if(GBL_LANE STREQUAL "ci")`, so a record-only edit never runs it. The always-on hygiene job runs `hygiene.tree`, which catches home paths and credentials but not 64-hex digests, BIOS/save filenames, binary content, or overclaim. The `records` label and the hygiene test preset's `records` filter (`CMakePresets.json:125`) indicate the intended selection, but the test is not registered in the hygiene lane, so the label is inert there. Phase45 solved this exact CR-01 gap with a `ci OR hygiene` registration (`tests/ci_gates.cmake:37-45`).

**Fix:** Move the registration into a `ci OR hygiene` block (Python3 is already resolved there, e.g. after `tests/ci_gates.cmake:37-67`), add `gates.phase48.replay.unit gate,records,unit` to `tests/inventory/hygiene.txt`, and confirm the hygiene preset selects it. If ci-only is truly intended, document why the record's change class is exempt and add a separate always-on check for digest/BIOS/save/overclaim content.

### WR-02: Home-path forbidden patterns miss Linux and Windows home paths

**File:** `tests/gates/phase48_replay.py:61-73`
**Issue:** The gate forbids `/private/`, `/Users/`, and `~/` but not `/home/<user>` or `C:\Users\<user>`. Threat T-48-01 states the gate refuses "home path" generally. Reproduced: `evidence: <home>/rom.gba` passes the gate with no finding. The project's CI is Linux and the Phase 44 replay was a Linux container run, so a Linux host path is a realistic leak. (The always-on `hygiene.tree` catches `/home/` and `C:\Users\`, but the record-specific gate does not, and its own `test_home_path_is_reported` only exercises `/Users/`.)

**Fix:** Add patterns for `/home/[A-Za-z0-9._-]+`, `[A-Za-z]:\\Users\\[A-Za-z0-9._-]+` (and optionally `/root/`), and consider `re.IGNORECASE` so `/Private/` and `/USERS/` cannot evade on case-insensitive filesystems. Add a negative control for a Linux home path.

### WR-03: stop_reason/termination are format-checked, not value-pinned

**File:** `tests/gates/phase48_replay.py:156-159`
**Issue:** The gate requires a lowercase-hyphenated token but does not require `no-bios-irq`:

```python
for key in ("stop_reason", "termination"):
    value = header.get(key, "")
    if not TOKEN_RE.match(value):
        findings.append(...)
```

A well-formed but fabricated stop (`stop_reason: fake-stop`, `termination: fake-stop`) passes, so the phase's "next stop named / no overclaim" honesty goal is only weakly enforced. Reproduced: both mutations pass. The plan specified token-format validation, but pinning the observed value closes the gap cheaply and is consistent with how the gate pins `status`, `bios_provider`, `loader_admission`, `frame_state`, etc.

**Fix:** Add `("stop_reason", "no-bios-irq")` and `("termination", "no-bios-irq")` to `REQUIRED_VALUES` (or an explicit equality check), and add a negative control for a valid-but-wrong token.

## Info

### IN-01: 64-hex digest detection evades on split or embedded digests

**File:** `tests/gates/phase48_replay.py:61-62`
**Issue:** The forbidden check runs on raw `text`, so a digest split across whitespace or lines (`<32 hex>\n<32 hex>` or `<32 hex> <32 hex>`) is not matched; a digest embedded in a 65+ hex run also evades because of the hex lookarounds. Reproduced: all three pass. The 65+ hex case is contrived, but the split case is plausible for a wrapped Markdown body.

**Fix:** Also scan a whitespace-stripped copy, e.g. `re.sub(r"\s+", "", text)`, for the 64-hex pattern, or document the limitation. Add a control for the split case.

### IN-02: `next_stop_cycles` check crashes on non-decimal Unicode digits

**File:** `tests/gates/phase48_replay.py:171-176`
**Issue:** `str.isdigit()` returns true for characters such as `²`, but `int("²")` raises `ValueError`. A record with `next_stop_cycles: ²` therefore raises an uncaught traceback (exit 1) instead of producing a clean finding. It still fails closed, but the test suite does not cover it and the CLI output is a stack trace rather than `phase48-replay: ...`.

**Fix:** Use `re.fullmatch(r"[0-9]+", cycles)` (ASCII decimal only) or wrap `int(cycles)` in `try/except ValueError` and append the "not decimal" finding.

### IN-03: Negative-control coverage gaps

**File:** `tests/gates/test_phase48_replay.py:70-98`
**Issue:** `test_present_digest_is_reported` uses a 40-hex value, so it exercises the wrong-value path rather than the 64-hex forbidden path (the latter is only covered generically by `test_forbidden_digest_is_reported`); `.srm` and one of the two BIOS-filename patterns are not independently controlled; `next_stop_pc: not-recorded` acceptance and non-UTF-8/repeated-key frontmatter are untested; and no test asserts the digest is absent from stderr (which would have caught CR-01).

**Fix:** Add controls for a 64-hex `rom_digest`, `.srm`, the second BIOS-filename pattern, `next_stop_pc: not-recorded`, a non-UTF-8 file, a repeated key, and a stderr-redaction assertion.

---

_Reviewed: 2026-12-10T00:34:21Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
