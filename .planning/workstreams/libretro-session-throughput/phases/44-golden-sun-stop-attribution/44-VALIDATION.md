---
phase: "44"
slug: golden-sun-stop-attribution
status: draft
nyquist_compliant: true
wave_0_complete: false
created: "2026-12-06"
---

# Phase 44 - Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Python `unittest` (stdlib, Python 3.8-compatible) for `tests/gates/test_phase44_trace.py`; CTest registers it as `gates.phase44.trace.unit`; shell `<automated>` blocks per task |
| **Config file** | none: the gate registers through `tests/ci_gates.cmake` and one row in `tests/inventory/ci.txt` (plan 03) |
| **Quick run command** | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace` |
| **Full suite command** | `ctest --test-dir build/ci -R "gates[.]phase(37\|41\|43\|44)" --output-on-failure` and `sh scripts/verify-phase37-fast.sh` and `cmake --workflow --preset ci` |
| **Estimated runtime** | quick run under 30 seconds; the fast script and ci workflow take several minutes and run in the background |

The real run steps (plans 08, 09, 10 task 3, 11 task 2) need Docker and the ignored `private/` tree and are local-only. They are never registered in CI, never run in a fresh clone (they refuse with `private-evidence-missing`), and their outcome is recorded in SUMMARY lines and in the tracked, validated record.

---

## Sampling Rate

- **After every task commit:** Run the quick run command
- **After every plan wave:** Run the quick run command plus `sh scripts/hygiene.sh --tree`
- **Before `/gsd-verify-work`:** The full suite command must be green on a clean tree (plan 13)
- **Max feedback latency:** 30 seconds for the quick run

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 44-01-01 | 01 | 1 | TRACE-01, TRACE-02 | T-44-01 | strict parse of runner JSON, no value field kept, decode never names a BIOS service | integration (synthetic ROMs) | `python3 -B tests/gates/phase44_trace.py write-control-roms` then `observe` | ❌ W0 | ⬜ pending |
| 44-01-02 | 01 | 1 | TRACE-01, TRACE-02 | T-44-02 | parse, decode and scan mutations refused | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace` | ❌ W0 | ⬜ pending |
| 44-02-01 | 02 | 2 | TRACE-01, TRACE-02 | T-44-03 | observation schema, renderer, blocked record without observation values | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace.RenderTests` | ❌ W0 | ⬜ pending |
| 44-02-02 | 02 | 2 | TRACE-01, TRACE-02 | T-44-03 | validator recomputes derived fields, refuses forbidden claims and home paths | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace.RecordTests` | ❌ W0 | ⬜ pending |
| 44-02-03 | 02 | 2 | TRACE-01, TRACE-02 | T-44-04 | mutation battery | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace` | ❌ W0 | ⬜ pending |
| 44-03-01 | 03 | 3 | TRACE-01 | T-44-05 | one inventory row, one CTest, ROW_AFTER updated in the same commit | CTest | `ctest --test-dir build/ci -R "gates[.]phase(41\|43\|44)[.]"` | ❌ W0 | ⬜ pending |
| 44-03-02 | 03 | 3 | TRACE-01 | T-44-06 | registration, coupling, no-threshold and compatibility checks | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace` | ❌ W0 | ⬜ pending |
| 44-04-01 | 04 | 4 | TRACE-03 | T-44-07 | outcome classes and option taxonomy, no BIOS or HLE code | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace.OptionsTests` | ❌ W0 | ⬜ pending |
| 44-04-02 | 04 | 4 | TRACE-03 | T-44-08 | validate-options refuses decisions and implementation claims | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace.OptionsTests` | ❌ W0 | ⬜ pending |
| 44-04-03 | 04 | 4 | TRACE-03 | T-44-09 | check-no-code-change over src, include, runner, adapters | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace.NoCodeChangeTests` | ❌ W0 | ⬜ pending |
| 44-05-01 | 05 | 5 | TRACE-01 | T-44-08 | invariant container arguments, decoy-only sensitivity variant, inspect gate, output splitter | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.ContainerArgvTests test_phase44_container.SensitivityArgvTests test_phase44_container.InspectTests` | ❌ W0 | ⬜ pending |
| 44-05-02 | 05 | 5 | TRACE-01 | T-44-09 | allow-listed bounded Docker client, in-process fake transport, stub docker | unit (fake docker) | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.DockerClientTests test_phase44_container.StubSmokeTests` | ❌ W0 | ⬜ pending |
| 44-05-03 | 05 | 5 | TRACE-01 | T-44-09, T-44-10 | name-guarded cleanup, no prune, command hook | unit (fake docker) | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.CleanupTests` | ❌ W0 | ⬜ pending |
| 44-06-01 | 06 | 6 | TRACE-01, TRACE-02 | T-44-11 | pinned Dockerfile, controls script, clone-snapshot build context probed on the host, build receipt | unit (static) plus host configure probe | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.DockerfileTests` | ❌ W0 | ⬜ pending |
| 44-06-02 | 06 | 6 | TRACE-01, TRACE-02 | T-44-12, T-44-13 | decoy-first controls, every denial probe proven able to succeed, fail-fast mapping, parity | unit (fake docker) | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.ControlGateTests test_phase44_container.SensitivityControlTests` | ❌ W0 | ⬜ pending |
| 44-07-01 | 07 | 7 | TRACE-01, TRACE-02 | T-44-14, T-44-15 | exact-name lstat-only ROM guard, blocking pre-launch gate | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.RunGateTests test_phase44_container.PrelaunchReuseTests` | ❌ W0 | ⬜ pending |
| 44-07-02 | 07 | 7 | TRACE-01, TRACE-02 | T-44-16 | three attempts, integrity check, observation assembly | unit (stub docker) | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.RunAttemptsTests` | ❌ W0 | ⬜ pending |
| 44-08-01 | 08 | 8 | TRACE-01 | T-44-17 | real image build, private build receipt, no owner file | local run | `python3 -B tests/gates/phase44_trace.py build` (background) | n/a (local) | ⬜ pending |
| 44-08-02 | 08 | 8 | TRACE-01, TRACE-02 | T-44-18 | real decoy controls and parity on synthetic ROMs, no owner file | local run | `python3 -B tests/gates/phase44_trace.py controls` | n/a (local) | ⬜ pending |
| 44-09-01 | 09 | 9 | TRACE-01 | T-44-19, T-44-20 | blocking pre-launch gate with the file's mode, metadata only | local run (owner file) | `python3 -B tests/gates/phase44_trace.py run --gate-only` | n/a (local) | ⬜ pending |
| 44-09-02 | 09 | 9 | TRACE-01, TRACE-02 | T-44-21, T-44-22, T-44-23 | three bounded attempts, private observation, summary lines only | local run (owner file) | `python3 -B tests/gates/phase44_trace.py run` | n/a (local) | ⬜ pending |
| 44-10-01 | 10 | 10 | TRACE-01, TRACE-02 | T-44-24, T-44-25 | conditional read-only driver proven against the runner on synthetic ROMs | integration (host) | `cc ... scripts/golden-sun/stop_driver.c` and parity check | conditional | ⬜ pending |
| 44-10-02 | 10 | 10 | TRACE-01, TRACE-02 | T-44-25 | driver attempt parsing and second-pass equality | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.DriverTests` | conditional | ⬜ pending |
| 44-10-03 | 10 | 10 | TRACE-01, TRACE-02 | T-44-26 | second pass with the driver, same limits as plan 09 | local run (owner file) | `python3 -B tests/gates/phase44_trace.py run --with-driver` | conditional | ⬜ pending |
| 44-11-01 | 11 | 11 | TRACE-01, TRACE-02 | T-44-28 | finalize-observation refuses an incomplete cleanup | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_container.FinalizeTests` | ❌ W0 | ⬜ pending |
| 44-11-02 | 11 | 11 | TRACE-01 | T-44-28 | task image and containers removed, deletion recorded, base image kept | local run | `python3 -B tests/gates/phase44_trace.py cleanup` | n/a (local) | ⬜ pending |
| 44-11-03 | 11 | 11 | TRACE-01, TRACE-02 | T-44-27 | tracked record generated, validated, tamper-proof | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace.TrackedRecordTests` | ❌ W0 | ⬜ pending |
| 44-12-01 | 12 | 12 | TRACE-03 | T-44-30 | tracked options note validated, decision stays owner-pending | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace.TrackedOptionsTests` | ❌ W0 | ⬜ pending |
| 44-12-02 | 12 | 12 | TRACE-01, TRACE-02 | T-44-29 | docs section with the verbatim claim ceiling | static | `grep -c '^## Golden Sun stop attribution$' docs/verification.md` | ❌ W0 | ⬜ pending |
| 44-12-03 | 12 | 12 | TRACE-01, TRACE-02, TRACE-03 | T-44-29 | docs claim check tied to the tracked record | unit | `cd tests/gates && python3 -B -m unittest -v test_phase44_trace.DocsTests` | ❌ W0 | ⬜ pending |
| 44-13-01 | 13 | 13 | TRACE-01, TRACE-02, TRACE-03 | T-44-31 | full local gate, pinned-file and code-diff boundaries | full suite | `sh scripts/verify-phase37-fast.sh` and `cmake --workflow --preset ci` (background) | ✅ | ⬜ pending |
| 44-13-02 | 13 | 13 | TRACE-01, TRACE-02, TRACE-03 | T-44-32 | no rights-bearing tracked content, no Docker residue | audit | `sh scripts/hygiene.sh --tree` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/gates/phase44_trace.py` - helper created by plan 01 (tracer)
- [ ] `tests/gates/test_phase44_trace.py` - unit module created by plan 01, extended by every later plan
- [ ] `tests/gates/phase44_container.py` and `tests/gates/test_phase44_container.py` - container module and its tests created by plan 05 (star-imported by the registered test module)
- [ ] `tests/gates/phase44_testutil.py` - shared repo-local-identity temporary git repository helper created by plan 04
- [ ] `tests/gates/phase44_docker_stub.sh` and `phase44_docker_stub.py` - hermetic Docker stub and in-process fake created by plan 05

No framework install: the module uses only the Python standard library and the existing CTest setup.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| The run against the owner's file | TRACE-01, TRACE-02 | The file is owner-rights content that never enters CI or source control; Docker and `private/` exist only locally | Plan 09 steps: gate-only first, then the full run; the validated tracked record is the durable result and is checked hermetically by CI |
| The owner's G4 BIOS/HLE choice | TRACE-03 | Authority over authored BIOS-stub code belongs to the owner (`blocking-human`) | The owner reads `44-G4-OPTIONS.md` after the milestone; this phase decides nothing |

All other behaviors have automated verification.

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s for the quick run
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
