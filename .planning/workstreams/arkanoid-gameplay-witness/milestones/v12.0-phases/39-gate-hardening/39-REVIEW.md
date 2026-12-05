---
phase: 39-gate-hardening
reviewed: 2026-12-05T00:00:00Z
depth: standard
files_reviewed: 10
files_reviewed_list:
  - docs/verification.md
  - tests/ci_gates.cmake
  - tests/gates/phase37_arm.py
  - tests/gates/phase37_compare.py
  - tests/gates/python_gate_controls.py
  - tests/gates/test_phase37_arm.py
  - tests/gates/test_phase37_compare.py
  - tests/gates/test_phase37_fresh_clone.py
  - tests/gates/test_phase37_receipts.py
  - tests/inventory/ci.txt
findings:
  critical: 0
  warning: 3
  info: 3
  total: 6
status: issues_found
---

# Phase 39: Code Review Report

**Reviewed:** 2026-12-05
**Depth:** standard
**Files Reviewed:** 10
**Status:** issues_found

## Summary

The private-evidence guard, `validate` subcommand, mutation-control driver and CTest registration are mostly sound.

- I ran the mutation controls `clean_copy`, `broken_arm`, `broken_guard`, `broken_compare_guard`, `broken_compare`, `broken_validate_schema` and `broken_validate_stale` locally. Each passed and failed for the named reason.
- Containment in `validate` resolves symlinks and `..` before any hashing, and the tests cover that.
- The CMake registration and `ci.txt` entries are consistent and sorted.
- I found no Python 3.8 incompatibilities. Only `phase37_arm.py` and `phase37_compare.py` use PEP 585 or `X | Y` annotations, and both import `__future__.annotations`. I could not run 3.8 here, so this rests on grep.
- There are no Critical issues. The Warnings are a guard-ordering and dead-constant gap in compare, validate completeness holes, and a double read in the nested lane validation.

## Warnings

### WR-01: compare guard runs after module load, and `PRIVATE_DEPENDENT_COMMANDS` is not used by `main`

**File:** `tests/gates/phase37_compare.py:2375-2378` (constant at `:2336`)
**Issue:** `main()` calls `modules()` before the `try` and before `require_private_evidence(ROOT)`.
- `modules()` executes `phase35_benchmark.py` and `phase36_profile.py` through `load_module`. On a fresh clone, any import-time failure in those modules surfaces as a traceback before the guard can emit `private-evidence-missing`. The docs and `test_phase37_fresh_clone` promise no side effects and no traceback.
- `require_private_evidence` is called unconditionally for every command. `PRIVATE_DEPENDENT_COMMANDS` is only consumed by the tests. The arm driver gates on its constant, but compare does not. Adding a private-free compare command would silently be guarded, and editing the constant would not change behavior.

**Fix:**
```python
args = parser.parse_args()
try:
    if args.command in PRIVATE_DEPENDENT_COMMANDS:
        require_private_evidence(ROOT)
    phase35, phase36 = modules()
    ...
```

### WR-02: `validate` can pass a receipt whose retained reports were never checked

**File:** `tests/gates/phase37_arm.py:1657-1666` (`collect_retained`) and `:1710-1716`
**Issue:** `collect_retained` only recognises dicts that contain both `path` and `sha256`. Anything else is recursed into and ignored.
- A tampered or buggy receipt can omit `sha256` from an entry, wrap entries in a list, or leave `retained_reports` as `{}`. It then validates with `absent=[]`, and no digest or containment check runs. The same happens for the cost receipt's `retained_reports.before/after`.
- A stale-digest gate that skips unrecognised shapes is a fail-open path. `receipt-malformed` is only raised for entries that already have a `sha256`.

**Fix:** After collecting, require at least one entry per kind, and reject any dict that has a `path` key without `sha256` (and vice versa). Reject lists inside `retained_reports`. For example:
```python
if "path" in node or "sha256" in node:
    if not ("path" in node and "sha256" in node):
        fail("validate", "receipt-malformed", f"retained report {prefix}: path/sha256 pair incomplete")
    found.append(...)
elif isinstance(node, list):
    fail("validate", "receipt-malformed", f"retained report {prefix}: unexpected list")
```
Then `if not entries: fail("validate", "receipt-malformed", "no retained reports")`, if empty is not a legitimate shape. I did not confirm whether any real receipt has an empty `retained_reports`.

### WR-03: nested lane receipt is hashed, then re-read, and parsed with a widened containment root

**File:** `tests/gates/phase37_arm.py:1747-1752`
**Issue:** The lane receipt referenced by a cost receipt is hashed via `sha_file(candidate)` and then read again with `candidate.read_bytes()` for recursive validation.
- There is a window between the two reads in which the bytes can change, so what is parsed need not be what was digest-checked.
- The second read skips the `MAX_REPORT_BYTES` and regular-file checks that `sha_file` applies.
- The recursion passes `candidate.parent` as `receipt_dir`, which becomes an allowed containment root for the nested receipt. The nested receipt's reports are therefore allowed anywhere beside the lane receipt, not only under the original receipt directory.

**Fix:** Read the bytes once, then hash and parse the same buffer. For example, implement `read_regular_bytes(path)` (lstat checks plus a size cap) and use it for both. Pass the outer `receipt_dir` through the recursion (or intersect roots) so nesting cannot broaden containment.

## Info

### IN-01: Mutation controls only assert that expected tests fail, not that nothing else does

**File:** `tests/gates/python_gate_controls.py:171-179`
**Issue:** The control passes whenever every name in `expect` appears among the failures. Other failures are tolerated.
- The `broken_arm` control also fails six other tests, and `broken_guard` fails 17 failure lines that include duplicates from subTests.
- A mutation that breaks the module in a gross way, such as a syntax error that makes everything error, would pass if the names happened to be collected. Syntax errors give an ImportError loader failure rather than named tests, so this is partly mitigated.

**Fix:** Print and dedupe failures, and add an optional `forbid`/`only` set or a max failure count for tighter controls.

### IN-02: Duck-typed catch-all in the arm `main`

**File:** `tests/gates/phase37_arm.py:1851-1855`
**Issue:** `except Exception` treats any exception that has string `code` and `detail` attributes as a refusal. This exists to accommodate foreign exception types, but it is implicit coupling. It can mask a genuine internal bug that happens to carry those attributes.

**Fix:** Catch the specific error types the phase35/36 helpers raise, or document which types this is for.

### IN-03: Stale CMake comment and fail-hard Python discovery

**File:** `tests/ci_gates.cmake:168-172`
**Issue:** The comment "Later plans add modules to this one-line list" is stale. The `foreach` list is already four modules, and `CLEAN_TARGETS` in `python_gate_controls.py` is a second list that must be kept in sync by hand. `find_package(Python3 3.8 REQUIRED ...)` makes the whole ci-lane configure fail if Python is missing, which may be intended.

**Fix:** Reword the comment to point at `CLEAN_TARGETS` as the other list to update, or derive one from the other. The timeouts are consistent: the control driver's internal 100 s is below the CTest 120 s.

---

_Reviewed: 2026-12-05_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
