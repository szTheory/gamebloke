---
schema: gamebloke.phase55-jsmolka/1
phase: 55
status: observed
revision: a7113b67e63f83a9b321696ddd7042ccfad6c881
eval_addresses: 0x08001D4C 0x08000934 0x08000350
registers: 12 7 12
cycle_limit: 50000000
process_timeout_seconds: 30
ci_gate: none
arm_stop: test 234 0xE15FF000
thumb_stop: test 227 0xC800
memory_result: zero
---

# Phase 55 jsmolka local pass-count record

This record transcribes the observed outcome of the local-only jsmolka CPU
suite lane on the current build. It is a local characterization, not a CI gate.

The pass counts below are bound to the pinned revision
`a7113b67e63f83a9b321696ddd7042ccfad6c881` and to the named stop tests and
opcodes recorded in the source audit (`docs/jsmolka-source-audit.md`). They are
"passed before a named profile stop", not a full-suite pass.

## Pass counts at the pinned revision

| Suite | Test labels | Named profile stop | Passed before the stop |
| --- | ---: | --- | ---: |
| ARM | 183 | test 234 (`CMP` with Rd=PC, `0xE15FF000`) | 91 |
| Thumb | 109 | test 227 (empty `LDM`, `0xC800`) | 102 |
| Memory | 13 | none; result register zero | 13 |

The test-label totals and the stop-test numbers are not one sequence, so no
unrun-after-stop remainder is derived here.

## Observed suite outcomes

| Suite | Status | Reason | Result register |
| --- | --- | --- | --- |
| ARM | `GUEST_STOP` | `unpredictable-instruction` | not observed; stopped before `eval` |
| Thumb | `GUEST_STOP` | `unpredictable-instruction` | not observed; stopped before `eval` |
| Memory | `PASS` | `register-eval-pass` | `0` |

The lane ran the three suites at the pinned revision with a 50,000,000-cycle
budget and a 30-second process timeout. The result documents are the authority,
not the lane exit code: the command exits non-zero because the ARM and Thumb
suites stop at the named profile stops.

## Scope

This is not a full-suite pass. The ARM and Thumb counts are the tests that
passed before a named profile stop; a named profile stop is a deliberate policy
stop, not a suite failure. The lane is local-only and is not a CI gate. It
makes no compatibility, hardware-accuracy, or playability claim. The three ROMs
carry Nintendo logo bytes and stay in ignored local fixture storage; no ROM or
derived digest is repeated here.
