# Phase 24: Bounded Retail Triage - Pattern Map

- **Mapped:** 2026-11-26
- **Files analyzed:** 3 planned files
- **Analogs found:** 3 / 3 planned files

The file paths match the two Phase 24 plans. The tracked runner provides the execution and observation interfaces. Every analog named in the table was confirmed with `git ls-files`.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `scripts/verify-retail-triage-local.py` | local CLI / evidence utility | bounded request-response and JSON receipt validation | `scripts/collect-hosted-proof.py`; `scripts/verify-libretro-local.sh`; `scripts/verify-phase11-baseline-triage.sh` | Python CLI and receipt patterns; local guard and evidence binding |
| `tests/retail_triage_local_test.py` | local integration test | generated inputs → real process or refusal control → assertions | `tests/terminal_frontend_test.py`; `tests/gates/diagnostic_admission.cmake` | Python subprocess controls and runner JSON assertions |
| `docs/retail-triage.md` | local operator guide | reproduction steps and evidence interpretation | `docs/verification.md`; `docs/evidence-contract.md` | bounded-run walkthrough and claim vocabulary |

## Pattern Assignments

### `scripts/verify-retail-triage-local.py`

Follow `scripts/collect-hosted-proof.py` for standard-library CLI arguments with `argparse` and `pathlib.Path`, argv-list subprocess calls, strict parsing of structured evidence, context checks before accepting receipts, and serializing a JSON receipt to fresh output. Its `admitted_log` rejects duplicate JSON keys and conflicting observations, and `collect` binds actual source revision and input digests to results. Adapt those patterns to the private enrollment and complete runner/profile/timeline bindings required by the plan. Hosted job handling and fixture admission are specific to the collector.

Use `scripts/verify-libretro-local.sh` for the entry-point CI guard, retrieval of the checkout root, ignored-storage checks and comparison against an expected digest. Use `validate_report` and the receipt reuse guards in `scripts/verify-phase11-baseline-triage.sh` for checked repository/build/result bindings and stale evidence refusal. The retail wrapper keeps raw output and all identifying fields private. Its outward status uses the allowlist defined by the plans.

### `tests/retail_triage_local_test.py`

Use `run_cli`, `run_refusals` and the monotonic process wait/cleanup in `tests/terminal_frontend_test.py` for argv-list subprocess calls, separate exit/stdout/stderr capture, bounded waits, positive companions to deliberate refusal cases, and temporary malformed inputs. Its terminal and PTY machinery is specific to that frontend. Use the canonical JSON assertions in `tests/gates/diagnostic_admission.cmake` for runner identity, `fixture.ran`, positive guest progress within `time.budget_cycles`, and expected outcomes. Assert a wrapper refusal also leaves the spawn sentinel untouched. Use generated assets in ignored scratch storage and exercise the same local entry point as the retail workflow.

### `docs/retail-triage.md`

Follow “Run the bounded checks,” “Reproduce the Playable 0 invocation” and “Inspect raw pixels and model limits” in `docs/verification.md`. Put cheap preflight before bounded execution, show how to replay a fixed input, and explain what each result and capture establishes. Use “Claim tuple,” “Result states” and “Runner and mailbox boundary” in `docs/evidence-contract.md` for the exact runtime vocabulary, separate artifact state, and the distinction between digest identity and permission. Use placeholder paths and describe how to verify the private handoff without rerunning guests. Document the scope and conditional scene decisions as defined by the plans.

### Existing runner interfaces

`runner/main.c` bounds and validates timed input scripts before calling `gbl_runner_execute`. `runner/run.h` defines the timed input, status/reason/refusal and postcondition, `ran`, ROM and input digests, cycle counters, observations, and termination. `runner/run.c` initializes termination as `not-started` and reports refusal, host and guest outcomes separately. `runner/result.c` serializes those observations in `gamebloke.result/1`.

Build the local receipt around those interfaces. The current runner supports machine progress and raw frame observations. Record named scene evidence separately, including unavailable observations and any private interpretation.

## Shared Patterns

### Admission and refusal

**Sources:** `runner/run.c` lines 1104-1203; `tests/gates/diagnostic_admission.cmake` lines 93-132.  
**Apply to:** preflight and negative-control cases.

Validate path/extent, image identity, build, profile, and timeline before starting the guest. Assert the runner stayed unstarted on missing or changed bindings. Keep `MISSING`, `REFUSED`, `SKIPPED`, `TIMEOUT`, `GUEST_STOP`, and `HARNESS_FAIL` distinct.

### Evidence binding and privacy

**Sources:** `scripts/verify-phase11-baseline-triage.sh` lines 276-303; `scripts/verify-libretro-local.sh` lines 64-68 and 195-199.  
**Apply to:** local receipt creation and reuse.

Bind each private receipt to its actual inputs and invalidate it when any binding changes. Keep receipts, images, saves, captures, and identifying source/path details ignored and local. A digest proves identity only; it does not establish rights.

### Repeatability and scene claims

**Sources:** `runner/run.h` lines 233-247; `runner/result.c` lines 1739-1900.  
**Apply to:** every bounded probe.

Use a fresh invocation and the same cycle-zero input schedule for every bound. Record observed guest cycles separately from the requested bound and host watchdog. Use raw video/audio digests only as repeatability evidence. Record the nearest confirmed semantic checkpoint separately; do not infer its cause from a matching timeout or status.

## No Analog Found

| File / Behavior | Role | Data Flow | Reason |
|---|---|---|---|
| Retail-scene semantic oracle for Mario Kart, WarioWare, or Hamtaro | utility / observation | transform | No tracked code recognizes these scenes. The plans use an existing supported signal where available and record when scene measurement is unavailable. |
| Private retail source/permitted-use receipt schema | model | transform | Existing receipts bind software, build and test evidence. The Phase 24 local manifest adds the separate owner authorization and permitted-use fields for these approved inputs. |

## Metadata

- **Analog search scope:** `runner/`, `scripts/`, `tests/`, `docs/`
- **Pattern extraction date:** 2026-11-26
