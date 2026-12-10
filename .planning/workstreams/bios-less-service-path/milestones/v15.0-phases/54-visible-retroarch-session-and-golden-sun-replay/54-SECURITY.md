---
phase: "54"
slug: "visible-retroarch-session-and-golden-sun-replay"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-10"
---

# Phase 54 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| frontend core-option string → adapter | Untrusted text crosses into the load decision | option string (`none` / `agb-hle` / other) |
| adapter → machine | The mask and boot state mutate machine state | validated mask + project-selected boot state |
| reset → adapter | A reset clears the mask, so the adapter restores the selection | cached mask + boot state |
| PPU publish → adapter freshness marker | The adapter trusts `capture_epoch` as the per-run freshness authority | capture epoch, capture state, rows |
| fixture file → consumer | The consumer admits a ROM only after a SHA-256 check | owned synthetic fixture bytes |
| consumer → gate | Report text is untrusted JSON read by a CMake judge | session report JSON |
| guest input → mailbox/frame | The proof must show the guest consumed the input | KEYINPUT, mailbox, frame hash |
| owner host → repository record | Human observations become tracked text | owner session record |
| launcher → host OS | RetroArch launch crosses the managed-host policy boundary | launch request |
| automated lane → human claim | Machine evidence must not become a presentation claim | report prose |
| owner-authorized ROM → runner | Rights-bearing content crosses only a local runtime path | local ROM bytes (never committed) |
| runner evidence → tracked record | Private evidence is sanitized before it is committed | sanitized observations |
| docs prose → gate | The controls twin scopes and validates the prose | docs text |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-54-01 | Tampering | `gamebloke_hle` read in `retro_load_game` | high | mitigate | Exact `strcmp` against `none`/`agb-hle`; any other non-empty value refuses the load with fixed text and destroys the machine; empty/unset stays the unchanged `none` path (`adapters/libretro/gamebloke_libretro.c:117-136,722-752`) | closed |
| T-54-02 | Tampering | CMake JSON judge | high | mitigate | `string(JSON ... ERROR_VARIABLE)` only; type and unsigned-decimal checks; report text never evaluated; controls twin `cases=58 all-ok` (`tests/gates/libretro_hle_session_oracle.cmake`) | closed |
| T-54-03 | Repudiation | `gbl_ppu_publish_if_complete` | medium | mitigate | `capture_epoch` increments only on the complete-160-row publish transition; equality and mutation tests prove a stale/ignored count is detected (`src/machine.c:2458-2477`; `tests/state_check.h:100,827,1015`) | closed |
| T-54-04 | Repudiation | input-response proof | high | mitigate | Owned input ROM writes the raw key and draws a marker; no-input vs held-input hashes differ; input-disabled fixture hash unchanged (`tests/fixtures/instruction_image.c:262-266,342-368,897-914`; `tests/gates/libretro_hle_session.cmake:274-307`) | closed |
| T-54-05 | Repudiation | `54-OWNER-SESSION.md` | high | mitigate | Blocking-human checkpoint; gate accepts the unfilled template but rejects presentation/playability/real-time claims; `claims: none` fixed; no screenshot committed (`tests/gates/phase54_owner_session.py:58-100`) | closed |
| T-54-06 | Information disclosure | tracked `54-REPLAY.md` | high | mitigate | Record omits ROM/input digests and private paths; gate forbids 64-hex digests, private/home paths, BIOS/save filenames; raw evidence stays in ignored `private/` (`tests/gates/phase54_replay.py:80-109,230-233`; `.gitignore:15`) | closed |
| T-54-07 | Repudiation | `docs/verification.md`, `docs/verify.md` | medium | mitigate | `doc_claim_check` requires the exact ceiling sentence and forbids playability/audible/real-time/frontend-qualification phrases (`tests/gates/libretro_hle_session_controls.cmake:313-371`) | closed |
| T-54-08 | Tampering | inventory and gate bypass | medium | mitigate | Sorted inventory rows; configure-time `gbl_inventory_compare`; controls twin registered beside the gate (`tests/inventory/ci.txt:989-990,999-1000`; `cmake/InventoryCompare.cmake:21-59`) | closed |
| T-54-09 | Tampering | deterministic state comparison | low | mitigate | Field added to equality and both digests; `phase10-preview-publish-epoch-accepted` mutation fails if ignored (`tests/state_check.h:100,827,1015`; `tests/determinism_test.c:4893-4894`; `src/cpu.c:5225`) | closed |
| T-54-10 | Elevation of privilege | `retro_reset` mask restore | medium | mitigate | Cache the validated mask at load; re-apply mask and boot state after `gbl_machine_reset`; refusal sets the sticky terminal flag (`adapters/libretro/gamebloke_libretro.c:490-506,746`) | closed |
| T-54-11 | Information disclosure | new DEBUG markers | low | mitigate | Markers carry only run counters, epochs, capture state, mask, and boot-state status; no ROM/private/save data (`adapters/libretro/gamebloke_libretro.c:502-504,636-642,747-751`) | closed |
| T-54-12 | Tampering | consumer fixture admission | medium | mitigate | `--expect-sha` checked before `dlopen` and before `load_game`; only owned synthetic fixtures accepted (`tests/libretro_hle_session.c:799-806,808,848`) | closed |
| T-54-13 | Elevation of privilege | RetroArch launch on the managed host | high | mitigate | Script refuses when `CI` is set, detects `kLSNoLaunchPermissionErr`/`kLSNoExecutableErr`, and stops; runbook states the managed host denies launch and must not be bypassed (`scripts/play-hle-session-local.sh:4-7,190-193,230-233`) | closed |
| T-54-14 | Tampering | save/state file creation | medium | mitigate | Task-local saves/states directories; post-run empty-directory check; `.info` keeps `savestate=false` and `libretro_saves=false` (`scripts/play-hle-session-local.sh:136-137,203-208`; `adapters/libretro/gamebloke_libretro.info:13,17`) | closed |
| T-54-15 | Repudiation | replay overclaim | high | mitigate | Record separates loader admission, next stop, frame validity, save access, and presentation; no compatibility/accuracy/playability claim; gate requires the phrases (`tests/gates/phase54_replay.py:80-90`) | closed |
| T-54-16 | Tampering | gate weakened to match an observation | medium | mitigate | Observed values pinned from the run; unit tests mutate each rule and require a stable failure; no check relaxed (`tests/gates/test_phase54_replay.py`; 36 tests) | closed |
| T-54-17 | Tampering | docs drift from the gate registrations | low | mitigate | Controls twin reads real `tests/core.cmake` and `tests/ci_gates.cmake`, requires gate names, and fails a synthetic removed-name copy with `registration-missing` (`tests/gates/libretro_hle_session_controls.cmake:423-449`) | closed |
| T-54-SC | Tampering | npm/pip/cargo installs | high | mitigate | No package-manager manifests or install steps; in-repo C17, CMake, Python, and vendored `third_party/libretro/libretro.h` | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|

No accepted risks.

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-10 | 18 | 18 | 0 | gsd-security-auditor |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-10
