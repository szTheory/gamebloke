# Phase 48: Golden Sun Route Replay (local/private) - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-09
**Phase:** 48-golden-sun-route-replay-local-private
**Areas discussed:** Replay environment, timed input, ROM digest visibility

---

## Replay environment

| Option | Description | Selected |
|--------|-------------|----------|
| Native current build | Fast; records build commit and host; ceiling is one build/host. | ✓ |
| Pinned Docker lane | Comparable to Phase 44; slower and depends on Docker. | |

**User's choice:** Native current build.

---

## Timed input

| Option | Description | Selected |
|--------|-------------|----------|
| Zero-event script | Valid timed script, preserves the Phase 44 route, records a script timeline. | ✓ |
| Minimal start press | May change the route and require iteration. | |

**User's choice:** Zero-event script.

---

## ROM digest visibility

| Option | Description | Selected |
|--------|-------------|----------|
| Private-only digest | Tracked record omits the digest; private evidence keeps it. | ✓ |
| Include in tracked record | Owner-visible choice; records identity in repo history. | |

**User's choice:** Private-only digest.

---

## Decided autonomously

- [Run] `gamebloke-run` with `--profile profiles/agb-hle.json`, the Phase 44
  cycle budget, an input script, and exception trace.
- [Evidence] Private result JSON and trace under ignored
  `private/phase48-golden-sun/`.
- [Gate] Hermetic text gate requiring the record fields and forbidding
  ROM/BIOS digests, private paths, and binary content.

## Claude's Discretion

Trace mask, exact budget within the Phase 44 budget, private evidence names, and
next-stop label wording.

## Deferred Ideas

Playability/compatibility/accuracy/real-time/presentation, other BIOS services,
save media, and Phase 49 close-out.
