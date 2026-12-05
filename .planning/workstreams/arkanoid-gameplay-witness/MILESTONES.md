# Milestones

## v12.0 Arkanoid Gameplay Witness (Shipped: 2026-12-05)

**Phases completed:** 3 phases, 11 plans, 9 tasks

**Key accomplishments:**
- Gate hardening: Python gate unit tests run under CTest and the CI inventory, receipt `validate` subcommands reject malformed, stale and wrong-schema receipts, and a fresh clone fails clearly with `private-evidence-missing`.
- Semantic menu-to-gameplay witness: a source-grounded oracle (two IWRAM witnesses) shows a timed START press moves the patched Arkanoid fixture from menu to in-game; no-input and wrong-input controls stay in the menu, replay is byte-identical, six negatives fail for the right reason.
- In-game measurement: six ABBA matched pairs per series on the same workload with spread, guest-work equality and capture separation (PCM about 20 percent; video hash not separable), bound to the Phase 40 witness.
- Stop-reason triage: every stop, refusal and unsupported event is recorded with its cause; a BIOS-none SWI/IRQ stop exits 3 with an owner-decision file and is never worked around. None was met on the path.
- CI reliability: timeouts recalibrated as hang detectors at about 1.5x observed maxima with job budgets above the lane cap (PRs #16 and #19).
- Ceiling: patched fast-boot build, BIOS-none, headless, one host; no speed verdict, real-time, frontend, audio, adapter or hardware claim. Tags and releases remain an owner decision; none was created.

---
