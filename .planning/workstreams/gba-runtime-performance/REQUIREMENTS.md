# Requirements: Gamebloke

**Defined:** 2026-12-03  
**Milestone:** v11.0 GBA Runtime Performance  
**Core Value:** A fresh Gamebloke instance, given a named GBA profile, content,
and timed logical input, produces deterministic, observable, evidence-backed
machine behavior, and every result says exactly what it proves and what it
does not.

## v1 Requirements

### Reproduction and Measurement

- [x] **PERF-01**: A bounded local Release benchmark uses the admitted,
  source-built `rkanoid-fast-smoke` fixture, a fixed input schedule, explicit
  guest-work bounds, and fresh machine state per sample. Its machine-readable
  receipt binds source/build identity, fixture identity, profile and BIOS mode,
  input and bounds, host/toolchain, callback mode, guest progress, valid-frame
  status, and per-sample elapsed time and throughput. Missing or skipped
  observations are explicit.
- [x] **PERF-02**: The same benchmark separates guest execution, video/audio
  callback and capture work, and host setup from one another. Comparisons vary
  one boundary at a time and do not treat capture-enabled timing as proof of
  audio synthesis cost or RetroArch host-audio behavior.

### Diagnosis and Improvement

- [x] **PERF-03**: A sampling profile tied to an identified symbolized build
  attributes the dominant runtime cost to named code paths before optimization
  targets are selected. Profiled runs are used for attribution; unprofiled
  Release runs determine throughput.
- [x] **PERF-04**: At least one profile-confirmed bottleneck is improved. On the
  same host and identical Release workload, the measured throughput increase
  exceeds the baseline's observed run-to-run spread. Guest behavior, valid
  frame semantics, deterministic replay, and applicable output invariants
  remain correct, with the comparison receipt preserved.

### CI Feedback

- [x] **PERF-05**: The canonical local verification command and a bounded CI
  lane reproduce the admitted benchmark and report emulator throughput
  separately from CI setup/build/test time. A meaningful negative control
  proves the correctness gate detects an invalid or deliberately slowed case.
  A CI speed threshold is enabled only if repeated same-runner measurements
  establish a useful margin over variance and its measured critical-path cost
  is acceptable; otherwise CI records characterization without claiming a
  performance regression gate.

## Future Requirements

- **PLAY-01**: Establish a semantic menu-to-gameplay witness and repeat the
  performance result on that exact guest workload before claiming gameplay
  performance.
- **HOST-01**: Measure RetroArch presentation, input-to-visible latency,
  keyboard hotkeys, and host-audio behavior through an authorized installed
  frontend route.
- **PLAY-02**: Qualify sustained real-time play across additional workload
  classes after the first fixture-specific bottleneck is addressed.

## Out of Scope

| Feature | Reason |
|---|---|
| Commercial game ROMs, BIOS files or implementation, and save access | The performance harness uses the already admitted public homebrew fixture; separate owner and rights gates remain. |
| RetroArch UI, F1/F3 hotkeys, and host audio quality | The current performance evidence is headless; frontend behavior needs its own host-bound observation. |
| Broad GBA compatibility or gameplay claims | The admitted fixture remains on its title menu and supplies only a named smoke workload. |
| Hardware accuracy or comparison claims against another emulator | Throughput measurements do not establish hardware fidelity. |
| New benchmark/profiler dependencies | Existing CMake, monotonic-clock, and native sampling tools are sufficient unless measured evidence changes that decision. |
| An arbitrary absolute CI FPS floor | A regression threshold requires repeated same-runner baselines, measured variance, a negative control, and a cost review. |

## Traceability

| Requirement | Phase | Status |
|---|---:|---|
| PERF-01 | Phase 35 | Complete |
| PERF-02 | Phase 35 | Complete |
| PERF-03 | Phase 36 | Complete |
| PERF-04 | Phase 37 | Complete |
| PERF-05 | Phase 37 | Complete |

**Coverage:**
- v1 requirements: 5 total
- Mapped to phases: 5
- Unmapped: 0

---
*Requirements defined: 2026-12-03*
