---
phase: "21"
slug: "installed-consumer-proof-and-libfuturo-fit"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-11-23"
---

# Phase 21 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CMake + CTest; standalone C17 consumer and local script |
| **Config file** | Root `CMakeLists.txt`, the independent `examples/installed-consumer/CMakeLists.txt`, and `scripts/check-installed-consumer.cmake` |
| **Quick run command** | `sh scripts/check-installed-consumer.sh --negative-controls` |
| **Final focused command** | `sh scripts/check-installed-consumer.sh --negative-controls --check-fit` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | Focused local consumer check measured 10–61 seconds; the latest clean package configure took 13.1 seconds. Canonical suite approximately 21 minutes based on Phase 20 measurement |

## Sampling Rate

- **After every task commit:** Run the task command listed below when the task changes the local consumer, diagnostic, package or fit evidence. Use the existing focused consistency check for unrelated prose changes.
- **After every plan wave:** Run that wave's final local command and retain the measured outcomes.
- **Before `$gsd-verify-work`:** Run the local consumer check and the canonical workflow; keep the local-only ROM outside public CI inventories and uploads.
- **Max feedback latency:** 60 seconds for the quick consumer path; canonical suite is a separate final gate.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 21-01-01 | 01 | 1 | CONS-01, EVID-02 | T-21-01, T-21-04, T-21-SC | Moved prefix and external consumer paths are verified through compiler/linker inputs. Fresh guest and literal A/V checks pass, and changed input timing produces the guest FAIL case. | integration | `sh scripts/check-installed-consumer.sh` | ✅ present | ✅ pass |
| 21-01-02 | 01 | 1 | EVID-01, EVID-02 | T-21-02, T-21-05 | Original BIOS-free image stays ignored and local. Provenance, rights, and independent literal expectations are validated with drift controls. | integration | `sh scripts/check-installed-consumer.sh --negative-controls` | ✅ present | ✅ pass |
| 21-02-01 | 02 | 2 | EVID-02 | T-21-03 | Invalid size, capacity, and budget requests preserve public observations and caller buffers. Corrected requests match clean runs. | integration | `sh scripts/check-installed-consumer.sh --negative-controls` | ✅ present | ✅ pass |
| 21-02-02 | 02 | 2 | INT-01 | T-21-06, T-21-07, T-21-SC | All four fit dimensions cite measured consumer and inspected LibFuturo evidence. Stale and incomplete report controls fail. | evidence consistency + end-of-phase judgment | `sh scripts/check-installed-consumer.sh --negative-controls --check-fit` | ✅ present | ✅ pass |

### Plan 21-01 execution evidence

- Local evidence root: `build/phase21-local/evidence/20261124T034437Z-56560/` (ignored).
- 21-01-01 passed the moved-prefix inventory/configure/link checks, two fresh-run semantic and literal A/V checks, the guest timing control, and the package-missing control.
- 21-01-02 passed the manifest-bound source and ROM digests, local-only rights checks, CI refusal, source revision/digest drift, ROM digest drift, broadened-permission, and separate video/audio mutation controls.
- Final fixture SHA-256: `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`. Frame and audio replay SHA-256 values are in the local `identity-and-replay.txt`; digests record identity/repeatability, not correctness or rights.

### Plan 21-02 execution evidence

- Final focused command: `sh scripts/check-installed-consumer.sh --negative-controls --check-fit`; passed five times against consumer revision `7161d87af8c1205243869a9986ec100990608736`, then passed against final consumer revision `c6751737abf4fe081a7b669580f7c5c31e7374ab` at `build/phase21-local/evidence/20261124T081236Z-34960/` (ignored). All six successful proof SHA-256 values were `645f8466cd04189c174fe6df47046882fe74e65b8fceb62c4850d30882430651`; the fixture digest stayed `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`. The final run took 20 seconds. An earlier run took 61 seconds, including a 13.1-second clean package configure; other runs took 10–11 seconds.
- The final focused gate passed exact package inventory with the injected symlink visible, FIFO ROM refusal without blocking, output-collision preservation, trailing-slash evidence symlink rejection, diagnostic output-symlink refusal, refusal canary and media mutation controls, stale and substring proof digest controls, exact fixture/consumer/LibFuturo identity controls, missing-dimension and fake comment/code/indented/mismatched-fence heading controls, bounded-probe request/cycle/observation consistency, and read-only LibFuturo HEAD/status/content recheck. LibFuturo remains outside the build and unchanged.
- Final canonical command after the bounded-probe source fix: `cmake --workflow --preset ci`; passed. Configure took 3.8 seconds and Ninja prepared the mutation target. The CTest JUnit record at `build/ci/junit.xml` reports 2,986 seconds (49m 46s): 551 of 1,277 selected tests passed and 726 were explicitly allowed skips. The `ci-post` inventory took 0.47 seconds and verified those counts. The longest individual checks were `profile.pos.copy` (929 seconds), `profile.nc.doc_missing_id` (929 seconds), `profile.nc.cpu_policy_value` (614 seconds), and `profile.nc.bus_policy_doc` (412 seconds); the profile checks overlapped, so their durations are not additive. The longer wall time than the earlier 1,129-second canonical pass came from the profile-control portion. Review found no redundant suite stage that could be removed without dropping distinct coverage; keep this final evidence and avoid another full rerun unless an input changes.
- Manifest-gated cross-phase regression: the first `sh scripts/verify-phase12-fast.sh` attempt exceeded the configured 600-second limit while chaining inherited Phase 7–12 checks and was terminated before completion; it reported no failing test. After the owner-authorized one-time increase to a 1,800-second limit, the same gate passed: Phase 7–11 inherited closure passed (247 seconds), and the exact eight Phase 12 selectors passed without skips. The original timeout was a resource-bound interruption, not a test failure.
- An earlier canonical attempt stopped at `hygiene.tree` because several historical planning documents contained absolute home paths. Those references were changed to repository-relative paths, the targeted hygiene check passed, and the full canonical workflow then passed. Its final output is retained in ignored `build/phase21-local/canonical-ci-rerun.log`.
- The diagnostic fixture and proof remained under ignored `build/phase21-local/`. No public CI, upload, redistribution, LibFuturo build, or external source change occurred.

## Wave 0 Requirements

- [x] `examples/installed-consumer/CMakeLists.txt` and public C consumer.
- [x] `scripts/check-installed-consumer.sh` for source/build relocation, package relocation, local diagnostic generation, and consumer execution.
- [x] Independently authored guest source and literal predicates available in the first runnable tracer (21-01-01).
- [x] Local manifest/notice, refusal and fit controls extend that tracer in the owning tasks above. All check commands remain local and generated ROM bytes remain ignored.

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Whether the fit recommendation is appropriate for a later dependency or contract decision | INT-01 | The report can be required to cite evidence and name gaps, but choosing to adopt LibFuturo remains a separate owner decision. | Review the four evidence-backed comparisons and the exact follow-up evidence requested; do not treat this phase's report as adoption approval. |

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Focused checks completed; one host run measured 61s including clean package configuration.
- [x] `nyquist_compliant: true` set in frontmatter after successful evidence is recorded.

**Approval:** automated validation complete. The local diagnostic remains authorized for Phase 21 verification only; hardware qualification and any later LibFuturo adoption decision remain outside this phase.

## Validation Audit 2026-11-24

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |

## Milestone Audit Corrections 2026-11-24

- The diagnostic notice source revision and SHA-256 were aligned with the existing manifest after source review found the notice still referenced the earlier generator revision. The generated ROM digest remains `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`.
- The LibFuturo fit report now distinguishes preflight short-capacity refusals from GabbaBoy's native output-full stop, which can map to `LF_BUFFER_TOO_SMALL` after execution starts. No rollback or zero native progress is inferred from unpublished output or zero public completed units.
- Focused recheck: `sh scripts/check-installed-consumer.sh --negative-controls --check-fit` passed at ignored evidence root `build/phase21-local/evidence/20261124T145718Z-93431/`. The proof SHA-256 remained `645f8466cd04189c174fe6df47046882fe74e65b8fceb62c4850d30882430651`; fixture SHA-256 remained `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`. Frame/audio SHA-256 values were `2ad21ea9c022e6b06d72802640988a42ab5a0ecf941f904196d16731bc8dedd1` and `32c6908d802c520d500c3c16835281fb2ffa353b64affa06993aebd621b46b22`.
- No implementation source changed, so the recorded canonical workflow result was not repeated.
